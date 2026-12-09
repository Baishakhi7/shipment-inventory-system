"""
OUTBOX RELAY - runs as its own process (container "shipment-outbox").

Loop forever:
  1. Read up to 100 events from outbox_events that aren't published yet
     (oldest first, so events stay in order).
  2. Append each one to the Redis stream  shiptrack:events:shipments
  3. Mark them published.

FOR UPDATE SKIP LOCKED: if you ever run two relays, each one locks the
rows it is working on and skips rows the other has locked - so the same
event isn't sent by both at the same time.

AT-LEAST-ONCE DELIVERY: if the relay crashes after sending to Redis but
before marking the row published, it sends that event again after a
restart. That's why every consumer ignores event_ids it has already seen.
"""
import json
import logging
import os
import time
from datetime import datetime, timezone

import redis

from app.database import SessionLocal
from app.models.shipment import OutboxEvent


logging.basicConfig(level=logging.INFO, format="%(asctime)s outbox-relay %(levelname)s %(message)s")
logger = logging.getLogger("outbox-relay")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
STREAM = os.getenv("SHIPMENT_EVENTS_STREAM", "shiptrack:events:shipments")
BATCH_SIZE = 100
IDLE_SLEEP_SECONDS = float(os.getenv("OUTBOX_POLL_SECONDS", "1"))

# Keep roughly the last 100k events in the stream (old ones are trimmed)
STREAM_MAX_LENGTH = 100_000


def publish_batch(db, redis_client) -> int:
    """Send one batch. Returns how many events were published."""
    events = (
        db.query(OutboxEvent)
        .filter(OutboxEvent.published_at.is_(None))
        .order_by(OutboxEvent.id)
        .limit(BATCH_SIZE)
        .with_for_update(skip_locked=True)
        .all()
    )
    if not events:
        return 0

    for event in events:
        redis_client.xadd(
            STREAM,
            {"event_id": event.event_id, "event_type": event.event_type, "event": event.payload},
            maxlen=STREAM_MAX_LENGTH,
            approximate=True,
        )
        event.published_at = datetime.now(timezone.utc)

    db.commit()
    return len(events)


def run_forever():
    redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    logger.info("Relaying outbox events to stream %s", STREAM)

    while True:
        db = SessionLocal()
        try:
            sent = publish_batch(db, redis_client)
            if sent:
                logger.info("Published %d event(s)", sent)
            else:
                time.sleep(IDLE_SLEEP_SECONDS)
        except (redis.RedisError, OSError) as error:
            # Redis down: nothing is lost - rows stay unpublished. Retry soon.
            db.rollback()
            logger.warning("Redis unavailable (%s); retrying in 3s", error)
            time.sleep(3)
        except Exception:
            db.rollback()
            logger.exception("Unexpected error; retrying in 3s")
            time.sleep(3)
        finally:
            db.close()


if __name__ == "__main__":
    run_forever()
