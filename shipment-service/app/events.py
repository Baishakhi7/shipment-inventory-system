"""
Building events: small JSON messages that describe something that
HAPPENED ("shipment SHP-1 was delivered"), so other services can react.

Event types we publish:
  shipment.created          a new order was placed
  shipment.status_changed   status moved (includes DELIVERED, CANCELLED)
  shipment.deleted          an admin deleted a shipment

Every event has a unique event_id. Messages can arrive more than once
(that's normal for queues), so consumers remember which ids they've
already handled and skip repeats.
"""
import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.shipment import OutboxEvent, Shipment


def shipment_snapshot(shipment: Shipment) -> dict:
    """Everything a consumer might need, so it never has to call us back."""
    return {
        "id": shipment.id,
        "tracking_number": shipment.tracking_number,
        "status": shipment.status,
        "customer_name": shipment.customer_name,
        "customer_email": shipment.customer_email,
        "origin": shipment.origin,
        "destination": shipment.destination,
        "warehouse_code": shipment.warehouse_code,
        "items": [
            {"sku": item.sku, "product_name": item.product_name, "quantity": item.quantity}
            for item in shipment.items
        ],
    }


def add_event(db: Session, event_type: str, shipment: Shipment, **extra) -> OutboxEvent:
    """
    Put an event in the outbox. Does NOT commit - the caller commits it
    together with the change it describes (that's the whole point).
    """
    db.flush()   # make sure the shipment has its id
    event = {
        "event_id": str(uuid4()),
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "shipment": shipment_snapshot(shipment),
        **extra,
    }
    row = OutboxEvent(
        event_id=event["event_id"],
        event_type=event_type,
        payload=json.dumps(event),
    )
    db.add(row)
    return row
