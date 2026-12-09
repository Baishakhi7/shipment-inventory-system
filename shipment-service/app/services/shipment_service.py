import logging
import os
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import CurrentUser, service_token
from app.models.shipment import Shipment, ShipmentItem, ShipmentStatusHistory
from app.schemas.shipment import (
    ShipmentCreate,
    ShipmentUpdate,
    ShipmentStatusUpdate
)


logger = logging.getLogger(__name__)


# ============================================================
# CONFIGURATION
# ============================================================

INVENTORY_SERVICE_URL = os.getenv(
    "INVENTORY_SERVICE_URL",
    "http://localhost:8001"
)


# ============================================================
# STATE MACHINE
# ============================================================
# For each status, the ONLY statuses it is allowed to move to.
# Like a board game: you can't jump from START straight to FINISH.
# DELIVERED and CANCELLED are "final" - nothing comes after them.
# A shipment can only be cancelled BEFORE it leaves the warehouse
# area (CREATED or PICKED_UP).

ALLOWED_TRANSITIONS = {
    "CREATED": {"PICKED_UP", "CANCELLED"},
    "PICKED_UP": {"IN_TRANSIT", "CANCELLED"},
    "IN_TRANSIT": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}

# Shipments in these states may be deleted.
# Anything that has left the warehouse must be kept as a record.
DELETABLE_STATUSES = {"CREATED", "CANCELLED"}


# ============================================================
# TALKING TO THE INVENTORY SERVICE
# ============================================================

def call_inventory(action: str, payload: dict) -> httpx.Response:
    """
    Ask the Inventory Service to reserve / release / fulfil an order.

    action: "reserve" | "release" | "fulfil"
    Raises 503 if the Inventory Service can't be reached.
    """
    try:
        return httpx.post(
            f"{INVENTORY_SERVICE_URL}/allocations/{action}",
            json=payload,
            headers={"Authorization": f"Bearer {service_token()}"},
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Inventory service unavailable"
        )


def items_payload(items) -> list[dict]:
    return [{"sku": item.sku, "quantity": item.quantity} for item in items]


def inventory_detail(response: httpx.Response, fallback: str) -> str:
    """Pass the Inventory Service's own message on (e.g. 'Unknown product(s): X')."""
    try:
        detail = response.json().get("detail")
        if isinstance(detail, str):
            return detail
    except ValueError:
        pass
    return fallback


def ensure_inventory_ok(response: httpx.Response, action: str):
    """Turn an Inventory Service reply into a clear error for our caller."""

    if response.status_code == 200:
        return

    if response.status_code == 404:
        raise HTTPException(
            status_code=404,
            detail=inventory_detail(response, "Product or warehouse not found")
        )

    if response.status_code in (401, 403):
        # Our service token was refused - a configuration problem
        # (e.g. the two services have different JWT_SECRETs)
        logger.error("Inventory rejected the service token (%s)", response.status_code)
        raise HTTPException(
            status_code=502,
            detail="Inventory service refused our credentials"
        )

    if response.status_code == 409:
        messages = {
            "reserve": "Insufficient inventory",
            "release": "Not enough reserved stock to release",
            "fulfil": "Not enough reserved stock to fulfil",
        }
        raise HTTPException(
            status_code=409,
            detail=inventory_detail(response, messages.get(action, "Inventory conflict"))
        )

    raise HTTPException(
        status_code=502,
        detail="Inventory service error"
    )


def add_history(db: Session, shipment: Shipment, from_status, to_status):
    """Write one row to the status history (audit trail)."""
    db.add(
        ShipmentStatusHistory(
            shipment=shipment,
            from_status=from_status,
            to_status=to_status
        )
    )


# ============================================================
# WHO CAN SEE WHAT
# ============================================================

def is_customer(user: CurrentUser) -> bool:
    return user.role == "customer"


def can_view(user: CurrentUser, shipment: Shipment) -> bool:
    """Staff and admin see everything; customers only their own."""
    if not is_customer(user):
        return True
    return shipment.customer_id == int(user.id)


def mask_name(name: str) -> str:
    """'Riya Sharma' -> 'R***' (for the public tracking page)."""
    return f"{name[:1]}***" if name else "***"


# ============================================================
# CREATE SHIPMENT  (with SAGA rollback)
# ============================================================

def create_shipment(
    db: Session,
    shipment_data: ShipmentCreate,
    user: CurrentUser
):
    """
    Two steps across two services:
      1. Inventory Service reserves the stock.
      2. We save the shipment in OUR database.

    If step 2 fails, step 1 must be undone, otherwise stock stays
    reserved for a shipment that doesn't exist.
    This "do, and undo if a later step fails" idea is the SAGA pattern
    (like a hotel booking being cancelled automatically when the
    flight booking fails).
    """

    # Customers always order for THEMSELVES: name and id come from
    # their token, whatever they typed. Staff can order for anyone.
    if is_customer(user):
        customer_id = int(user.id)
        customer_name = user.name or shipment_data.customer_name
    else:
        customer_id = shipment_data.customer_id
        customer_name = shipment_data.customer_name

    # 1. Reserve ALL items at ONE warehouse (the Inventory Service picks it)
    response = call_inventory("reserve", {
        "destination": shipment_data.destination,
        "items": items_payload(shipment_data.items),
    })
    ensure_inventory_ok(response, "reserve")

    allocation = response.json()
    warehouse = allocation["warehouse"]

    # 2. Save the shipment + its items (in our database)
    try:
        shipment = Shipment(
            tracking_number=f"SHP-{uuid4().hex[:8].upper()}",
            customer_name=customer_name,
            customer_id=customer_id,
            origin=warehouse["city"],
            destination=shipment_data.destination,
            warehouse_code=warehouse["code"],
            status="CREATED",
            items=[
                ShipmentItem(
                    sku=item["sku"],
                    product_name=item["product_name"],
                    quantity=item["quantity"],
                )
                for item in allocation["items"]
            ],
        )
        db.add(shipment)
        add_history(db, shipment, None, "CREATED")

        db.commit()
        db.refresh(shipment)
        return shipment

    except SQLAlchemyError:
        db.rollback()

        # COMPENSATING ACTION: give ALL the reserved items back
        try:
            undo = call_inventory("release", {
                "warehouse_code": warehouse["code"],
                "items": items_payload(shipment_data.items),
            })
            if undo.status_code != 200:
                logger.error(
                    "Saga rollback failed: could not release order at %s",
                    warehouse["code"]
                )
        except HTTPException:
            logger.error(
                "Saga rollback failed: inventory unreachable for %s",
                warehouse["code"]
            )

        raise HTTPException(
            status_code=500,
            detail="Could not create shipment; reservation was rolled back"
        )


# ============================================================
# READ
# ============================================================

def get_all_shipments(db: Session, user: CurrentUser):
    query = db.query(Shipment)

    # Customers: filter IN THE DATABASE to their own rows only
    if is_customer(user):
        query = query.filter(Shipment.customer_id == int(user.id))

    return query.order_by(Shipment.id.desc()).all()


def get_shipment_by_id(
    db: Session,
    shipment_id: int
):
    return db.query(Shipment).filter(
        Shipment.id == shipment_id
    ).first()


def get_shipment_by_tracking_number(
    db: Session,
    tracking_number: str
):
    return db.query(Shipment).filter(
        Shipment.tracking_number == tracking_number
    ).first()


# ============================================================
# UPDATE SHIPMENT DETAILS
# ============================================================

def update_shipment(
    db: Session,
    shipment: Shipment,
    shipment_data: ShipmentUpdate
):
    if shipment.status in {"DELIVERED", "CANCELLED"}:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot edit a {shipment.status} shipment"
        )

    shipment.customer_name = shipment_data.customer_name
    shipment.destination = shipment_data.destination

    db.commit()
    db.refresh(shipment)

    return shipment


# ============================================================
# STOCK HELPERS FOR AN EXISTING SHIPMENT
# ============================================================

def stock_payload(shipment: Shipment) -> dict:
    return {
        "warehouse_code": shipment.warehouse_code,
        "items": items_payload(shipment.items),
    }


def release_stock(shipment: Shipment):
    response = call_inventory("release", stock_payload(shipment))
    ensure_inventory_ok(response, "release")


# ============================================================
# UPDATE SHIPMENT STATUS
# ============================================================

def update_shipment_status(
    db: Session,
    shipment: Shipment,
    status_data: ShipmentStatusUpdate,
    user: CurrentUser
):
    """
    Move a shipment to its next status, following the state machine.

    Stock side effects:
      CANCELLED -> release reserved stock back to the shelf
      DELIVERED -> stock leaves the warehouse for good (fulfil)

    We call the Inventory Service FIRST. If it fails, the status
    does not change, so stock and status never disagree.
    """

    current_status = shipment.status
    new_status = status_data.status.value

    # Customers may only CANCEL their own shipment, never move it along
    if is_customer(user) and new_status != "CANCELLED":
        raise HTTPException(
            status_code=403,
            detail="Customers can only cancel a shipment"
        )

    # Same status -> nothing to do
    if new_status == current_status:
        return shipment

    # Is this move allowed?
    if new_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Invalid status transition: "
                f"{current_status} -> {new_status}"
            )
        )

    # Stock side effects
    if new_status == "CANCELLED":
        release_stock(shipment)

    elif new_status == "DELIVERED":
        response = call_inventory("fulfil", stock_payload(shipment))
        ensure_inventory_ok(response, "fulfil")

    # Update status + write history
    shipment.status = new_status
    add_history(db, shipment, current_status, new_status)

    db.commit()
    db.refresh(shipment)

    return shipment


# ============================================================
# DELETE SHIPMENT
# ============================================================

def delete_shipment(
    db: Session,
    shipment: Shipment
):
    """
    Only CREATED or CANCELLED shipments can be deleted.
    A CREATED shipment still holds reserved stock, so release it first.
    """

    if shipment.status not in DELETABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot delete a {shipment.status} shipment. "
                f"Only CREATED or CANCELLED shipments can be deleted."
            )
        )

    if shipment.status == "CREATED":
        release_stock(shipment)

    db.delete(shipment)
    db.commit()
