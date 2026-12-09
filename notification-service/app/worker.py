"""
NOTIFICATION WORKER - its own small service (container "notification-worker").

Listens to shipment events (consumer group "notifications") and emails
the customer about every step of their order. It doesn't know or care
about inventory - it just reacts to events. Adding it needed NO change
to the Shipment Service: that's the benefit of events.
"""
import logging
import os

import redis

from app.database import SessionLocal
from app.event_handlers import handle_shipment_event
from app.stream_consumer import StreamConsumer


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
STREAM = os.getenv("SHIPMENT_EVENTS_STREAM", "shiptrack:events:shipments")


def handle(event: dict) -> None:
    db = SessionLocal()
    try:
        handle_shipment_event(db, event)
    finally:
        db.close()


if __name__ == "__main__":
    StreamConsumer(
        redis.Redis.from_url(REDIS_URL, decode_responses=True),
        stream=STREAM,
        group="notifications",
        handler=handle,
    ).run_forever()
