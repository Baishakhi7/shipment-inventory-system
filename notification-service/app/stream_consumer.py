"""
Reading events from a Redis Stream with a CONSUMER GROUP.

(The same file is used by the Inventory worker and the Notification
worker. In a bigger company this would be a small shared library.)

HOW REDIS STREAMS WORK - like a shared logbook
  * The Shipment Service APPENDS events to the stream (XADD).
  * Each interested service is a CONSUMER GROUP ("inventory",
    "notifications"). Every group gets EVERY event - like two teams each
    reading the same logbook with their own bookmark.
  * Inside a group, each event goes to ONE worker (XREADGROUP), so you
    can run several workers to share the load.
  * When a worker finishes an event it ACKNOWLEDGES it (XACK).
    Until then the event sits in the group's PENDING list.

WHAT IF SOMETHING GOES WRONG?
  * Worker crashes / handler throws an error -> no XACK -> the event stays
    pending. After CLAIM_IDLE_MS, any worker CLAIMS it (XCLAIM) and tries
    again. That's automatic RETRY.
  * An event that fails MAX_ATTEMPTS times, or fails with a
    PermanentError (retrying can never help - e.g. bad data), is moved
    to a DEAD-LETTER stream  <stream>:dlq:<group>  and acknowledged, so
    it stops blocking. A human can inspect it later.
  * Redis may deliver an event MORE THAN ONCE (e.g. worker did the work
    but crashed before XACK). So handlers must be IDEMPOTENT: doing the
    same event twice must have the same effect as doing it once.
"""
import json
import logging
import socket
import time

import redis


logger = logging.getLogger("stream-consumer")


class PermanentError(Exception):
    """Retrying won't help - send the event straight to the dead-letter stream."""


class StreamConsumer:
    def __init__(
        self,
        redis_client: redis.Redis,
        stream: str,
        group: str,
        handler,
        consumer_name: str | None = None,
        max_attempts: int = 5,
        claim_idle_ms: int = 30_000,
        block_ms: int = 5_000,
        batch_size: int = 10,
    ):
        self.redis = redis_client
        self.stream = stream
        self.group = group
        self.handler = handler
        # e.g. "inventory-worker-3f2a..." - unique per running process
        self.consumer_name = consumer_name or f"{group}-{socket.gethostname()}"
        self.max_attempts = max_attempts
        self.claim_idle_ms = claim_idle_ms
        self.block_ms = block_ms
        self.batch_size = batch_size
        self.dead_letter_stream = f"{stream}:dlq:{group}"

    # ------------------------------------------------------------
    # setup
    # ------------------------------------------------------------

    def ensure_group(self) -> None:
        """
        Create the consumer group if it doesn't exist yet.
        id="0" = start from the BEGINNING of the stream, so events that
        were published before this worker ever ran are still processed.
        MKSTREAM = create the stream too if it's empty.
        """
        try:
            self.redis.xgroup_create(self.stream, self.group, id="0", mkstream=True)
            logger.info("Created consumer group %s on %s", self.group, self.stream)
        except redis.ResponseError as error:
            if "BUSYGROUP" not in str(error):   # BUSYGROUP = already exists, fine
                raise

    # ------------------------------------------------------------
    # handling one message
    # ------------------------------------------------------------

    def _process(self, message_id: str, fields: dict | None) -> None:
        if not fields:
            # The message was trimmed from the stream - nothing left to do
            self.redis.xack(self.stream, self.group, message_id)
            return

        try:
            event = json.loads(fields["event"])
            self.handler(event)
        except PermanentError as error:
            logger.error("Event %s can never succeed: %s", message_id, error)
            self._dead_letter(message_id, fields, f"permanent error: {error}")
            return
        except (KeyError, ValueError) as error:
            # Not valid JSON / missing fields: retrying won't fix it
            self._dead_letter(message_id, fields, f"malformed event: {error}")
            return
        except Exception:
            # Probably temporary (database down...). Leave it PENDING;
            # it will be claimed and retried later.
            logger.exception("Event %s failed; will retry", message_id)
            return

        self.redis.xack(self.stream, self.group, message_id)

    def _dead_letter(self, message_id: str, fields: dict, reason: str) -> None:
        self.redis.xadd(
            self.dead_letter_stream,
            {**fields, "original_id": message_id, "group": self.group, "error": reason},
        )
        self.redis.xack(self.stream, self.group, message_id)
        logger.error("Moved %s to %s (%s)", message_id, self.dead_letter_stream, reason)

    # ------------------------------------------------------------
    # retrying stuck messages
    # ------------------------------------------------------------

    def reclaim_stuck(self) -> int:
        """
        Look at messages that were delivered but never acknowledged for
        longer than claim_idle_ms (the worker crashed, or the handler
        failed). Retry them - or give up after max_attempts.
        """
        pending = self.redis.xpending_range(
            self.stream,
            self.group,
            min="-",
            max="+",
            count=self.batch_size,
            idle=self.claim_idle_ms,
        )
        handled = 0
        for entry in pending:
            message_id = entry["message_id"]

            if entry["times_delivered"] >= self.max_attempts:
                found = self.redis.xrange(self.stream, min=message_id, max=message_id)
                fields = found[0][1] if found else {"event": ""}
                self._dead_letter(
                    message_id, fields, f"gave up after {entry['times_delivered']} attempts"
                )
                handled += 1
                continue

            # Take ownership (this also counts as one more delivery)
            claimed = self.redis.xclaim(
                self.stream,
                self.group,
                self.consumer_name,
                min_idle_time=self.claim_idle_ms,
                message_ids=[message_id],
            )
            for claimed_id, fields in claimed:
                self._process(claimed_id, fields)
                handled += 1
        return handled

    # ------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------

    def run_once(self) -> int:
        """Retry stuck messages, then read new ones. Returns how many were handled."""
        handled = self.reclaim_stuck()

        response = self.redis.xreadgroup(
            self.group,
            self.consumer_name,
            {self.stream: ">"},          # ">" = messages never given to anyone in this group
            count=self.batch_size,
            block=self.block_ms,
        )
        for _stream, messages in response or []:
            for message_id, fields in messages:
                self._process(message_id, fields)
                handled += 1
        return handled

    def run_forever(self) -> None:
        while True:
            try:
                self.ensure_group()
                logger.info("Consumer %s listening on %s", self.consumer_name, self.stream)
                while True:
                    self.run_once()
            except (redis.ConnectionError, redis.TimeoutError, OSError) as error:
                logger.warning("Redis unavailable (%s); retrying in 3s", error)
                time.sleep(3)
