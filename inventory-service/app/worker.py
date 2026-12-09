"""
INVENTORY WORKER - runs as its own process (container "inventory-worker").

Listens to shipment events in Redis (consumer group "inventory") and
updates stock when shipments are delivered, cancelled or deleted.

Because this is separate from the API, the Shipment Service doesn't need
the Inventory API to be up when a parcel is delivered: the event waits
in Redis, and this worker applies it when it can.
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
        group="inventory",
        handler=handle,
    ).run_forever()
