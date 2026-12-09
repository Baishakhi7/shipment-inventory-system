"""
What the Inventory Worker does with each shipment event.

  shipment.status_changed -> DELIVERED : fulfil  (stock leaves for good)
  shipment.status_changed -> CANCELLED : release (back on the shelf)
  shipment.deleted while still CREATED : release
  anything else                        : ignore

IDEMPOTENT: one transaction does BOTH
   1. INSERT the event_id into processed_events
   2. change the stock
then COMMIT. If the event was already processed, step 1 fails on the
primary key -> nothing changes. If step 2 fails, the rollback also
removes step 1, so the event can be retried cleanly.
"""
import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache import invalidate_catalogue
from app.models.inventory import ProcessedEvent
from app.schemas.inventory import OrderItem
from app.services.allocation_service import (
    NotEnoughStock,
    UnknownProducts,
    UnknownWarehouse,
    fulfil_order,
    release_order,
)
from app.stream_consumer import PermanentError


logger = logging.getLogger("inventory-worker")


def stock_action(event: dict):
    """Which stock operation (if any) this event needs."""
    event_type = event.get("event_type")
    shipment = event.get("shipment") or {}

    if event_type == "shipment.status_changed":
        if event.get("to_status") == "DELIVERED":
            return fulfil_order
        if event.get("to_status") == "CANCELLED":
            return release_order

    if event_type == "shipment.deleted" and shipment.get("status") == "CREATED":
        return release_order

    return None


def handle_shipment_event(db: Session, event: dict) -> str:
    """Returns what happened: 'applied', 'duplicate' or 'ignored'."""
    action = stock_action(event)
    if action is None:
        return "ignored"

    shipment = event["shipment"]
    if not shipment.get("warehouse_code") or not shipment.get("items"):
        raise PermanentError("event has no warehouse or items")

    items = [OrderItem(sku=i["sku"], quantity=i["quantity"]) for i in shipment["items"]]

    # 1. claim the event id (fails if we've seen it before)
    db.add(ProcessedEvent(event_id=event["event_id"], event_type=event["event_type"]))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        logger.info("Skipping duplicate event %s", event["event_id"])
        return "duplicate"

    # 2. change the stock in the same transaction, then commit both
    try:
        action(db, shipment["warehouse_code"], items, commit=False)
    except (NotEnoughStock, UnknownProducts, UnknownWarehouse) as error:
        db.rollback()
        # The data doesn't add up - retrying won't change that
        raise PermanentError(
            f"{action.__name__} failed for {shipment.get('tracking_number')}: {type(error).__name__}"
        )

    db.commit()
    invalidate_catalogue()
    logger.info(
        "%s %s at %s",
        action.__name__, shipment.get("tracking_number"), shipment["warehouse_code"],
    )
    return "applied"
