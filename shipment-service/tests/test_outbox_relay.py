"""The relay moves outbox rows into the Redis stream."""
import json
import os

import pytest

from app import outbox_relay
from app.database import SessionLocal
from app.models.shipment import OutboxEvent
from tests.conftest import NEW_SHIPMENT


class FakeRedis:
    def __init__(self, fail=False):
        self.added = []
        self.fail = fail

    def xadd(self, stream, fields, maxlen=None, approximate=None):
        if self.fail:
            raise outbox_relay.redis.ConnectionError("redis down")
        self.added.append((stream, fields))


def unpublished():
    db = SessionLocal()
    try:
        return db.query(OutboxEvent).filter(OutboxEvent.published_at.is_(None)).count()
    finally:
        db.close()


def test_relay_publishes_in_order_and_marks_rows(client, inventory, shipment):
    client.patch(f"/shipments/{shipment['id']}/status", json={"status": "PICKED_UP"})
    fake = FakeRedis()

    db = SessionLocal()
    assert outbox_relay.publish_batch(db, fake) == 2
    db.close()

    assert [fields["event_type"] for _, fields in fake.added] == ["shipment.created", "shipment.status_changed"]
    assert json.loads(fake.added[0][1]["event"])["shipment"]["tracking_number"] == shipment["tracking_number"]
    assert unpublished() == 0

    db = SessionLocal()
    assert outbox_relay.publish_batch(db, fake) == 0      # nothing sent twice
    db.close()


def test_redis_down_keeps_events_waiting(client, inventory, shipment):
    db = SessionLocal()
    with pytest.raises(outbox_relay.redis.ConnectionError):
        outbox_relay.publish_batch(db, FakeRedis(fail=True))
    db.rollback()
    db.close()
    assert unpublished() == 1                               # still there, will retry


@pytest.mark.skipif(not os.getenv("REDIS_URL"), reason="needs a real Redis (set REDIS_URL)")
def test_relay_with_real_redis(client, inventory, shipment):
    import redis
    r = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    stream = "test:relay:" + shipment["tracking_number"]
    r.delete(stream)
    old = outbox_relay.STREAM
    outbox_relay.STREAM = stream
    try:
        db = SessionLocal()
        outbox_relay.publish_batch(db, r)
        db.close()
        entries = r.xrange(stream)
        assert len(entries) == 1
        assert entries[0][1]["event_type"] == "shipment.created"
    finally:
        outbox_relay.STREAM = old
        r.delete(stream)


@pytest.mark.skipif(not os.getenv("REDIS_URL"), reason="needs a real Redis (set REDIS_URL)")
def test_order_rate_limit_per_user(client, inventory, monkeypatch):
    from app.routers import shipments as router
    from tests.conftest import headers_for
    monkeypatch.setattr(router, "ORDER_LIMIT", 3)
    riya = headers_for("customer", sub="7")
    for _ in range(3):
        assert client.post("/shipments/", headers=riya, json=NEW_SHIPMENT).status_code == 201
    blocked = client.post("/shipments/", headers=riya, json=NEW_SHIPMENT)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    # a different customer is not affected
    assert client.post("/shipments/", headers=headers_for("customer", sub="8"),
                       json=NEW_SHIPMENT).status_code == 201
