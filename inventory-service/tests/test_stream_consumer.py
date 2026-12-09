"""
The consumer loop, tested against a REAL Redis (set REDIS_URL).
Checks: acknowledge on success, retry after failure, dead-letter after
too many failures or a permanent error, late-starting groups still get
old events, and two groups each get every event.
"""
import json
import os
import uuid

import pytest

from app.stream_consumer import PermanentError, StreamConsumer

pytestmark = pytest.mark.skipif(not os.getenv("REDIS_URL"), reason="needs a real Redis (set REDIS_URL)")


@pytest.fixture
def r():
    import redis
    client = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    yield client


@pytest.fixture
def stream(r):
    name = f"test:stream:{uuid.uuid4().hex[:8]}"
    yield name
    for key in r.keys(f"{name}*"):
        r.delete(key)


def publish(r, stream, n=1):
    for i in range(n):
        r.xadd(stream, {"event": json.dumps({"event_id": f"e{i}", "n": i})})


def consumer(r, stream, handler, group="inventory", **kw):
    c = StreamConsumer(r, stream, group, handler, consumer_name=f"{group}-test",
                       block_ms=10, claim_idle_ms=0, **kw)
    c.ensure_group()
    return c


def pending_count(r, stream, group="inventory"):
    return r.xpending(stream, group)["pending"]


def test_success_is_acknowledged(r, stream):
    seen = []
    c = consumer(r, stream, seen.append)
    publish(r, stream, 3)
    assert c.run_once() == 3
    assert [e["n"] for e in seen] == [0, 1, 2]
    assert pending_count(r, stream) == 0


def test_group_created_late_still_gets_old_events(r, stream):
    publish(r, stream, 2)                 # published BEFORE the worker existed
    seen = []
    consumer(r, stream, seen.append).run_once()
    assert len(seen) == 2


def test_two_groups_each_get_every_event(r, stream):
    inv, mail = [], []
    c1 = consumer(r, stream, inv.append, group="inventory")
    c2 = consumer(r, stream, mail.append, group="notifications")
    publish(r, stream, 2)
    c1.run_once(); c2.run_once()
    assert len(inv) == 2 and len(mail) == 2


def test_failure_is_retried_then_succeeds(r, stream):
    attempts = []

    def flaky(event):
        attempts.append(event["n"])
        if len(attempts) == 1:
            raise RuntimeError("database hiccup")

    c = consumer(r, stream, flaky)
    publish(r, stream, 1)
    c.run_once()                          # fails -> stays pending
    assert pending_count(r, stream) == 1
    c.run_once()                          # reclaimed -> succeeds
    assert attempts == [0, 0]
    assert pending_count(r, stream) == 0
    assert r.xlen(c.dead_letter_stream) == 0


def test_gives_up_after_max_attempts(r, stream):
    def always_fails(event):
        raise RuntimeError("still broken")

    c = consumer(r, stream, always_fails, max_attempts=3)
    publish(r, stream, 1)
    for _ in range(4):
        c.run_once()
    assert pending_count(r, stream) == 0
    dead = r.xrange(c.dead_letter_stream)
    assert len(dead) == 1
    assert "gave up after 3 attempts" in dead[0][1]["error"]
    assert json.loads(dead[0][1]["event"])["event_id"] == "e0"   # original kept


def test_permanent_error_goes_straight_to_dead_letter(r, stream):
    def bad(event):
        raise PermanentError("order references unknown warehouse")

    c = consumer(r, stream, bad)
    publish(r, stream, 1)
    c.run_once()
    assert pending_count(r, stream) == 0
    assert "unknown warehouse" in r.xrange(c.dead_letter_stream)[0][1]["error"]


def test_malformed_message_goes_to_dead_letter(r, stream):
    c = consumer(r, stream, lambda e: None)
    r.xadd(stream, {"event": "{not json"})
    c.run_once()
    assert r.xlen(c.dead_letter_stream) == 1
