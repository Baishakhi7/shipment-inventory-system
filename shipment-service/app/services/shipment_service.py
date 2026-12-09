import logging
import os
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import CurrentUser, service_token
from app.models.shipment import Shipment, ShipmentStatusHistory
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

def call_inventory(action: str, sku: str, quantity: int) -> httpx.Response:
    """
    Ask the Inventory Service to reserve / release / fulfil stock.

    action: "reserve" | "release" | "fulfil"
    Raises 503 if the Inventory Service can't be reached.
    """
    try:
        return httpx.patch(
            f"{INVENTORY_SERVICE_URL}/inventory/sku/{sku}/{action}",
            json={"quantity": quantity},
            headers={"Authorization": f"Bearer {service_token()}"},
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Inventory service unavailable"
        )


def ensure_inventory_ok(response: httpx.Response, action: str):
    """Turn an Inventory Service reply into a clear error for our caller."""

    if response.status_code == 200:
        return

    if response.status_code == 404:
        raise HTTPException(
            status_code=404,
            detail="Product SKU not found"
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
            detail=messages.get(action, "Inventory conflict")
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

    # 1. Reserve inventory (in the other service)
    response = call_inventory(
        "reserve",
        shipment_data.sku,
        shipment_data.quantity
    )
    ensure_inventory_ok(response, "reserve")

    # 2. Save the shipment (in our database)
    try:
        shipment = Shipment(
            tracking_number=f"SHP-{uuid4().hex[:8].upper()}",
            customer_name=customer_name,
            customer_id=customer_id,
            origin=shipment_data.origin,
            destination=shipment_data.destination,
            sku=shipment_data.sku,
            quantity=shipment_data.quantity,
            status="CREATED"
        )
        db.add(shipment)
        add_history(db, shipment, None, "CREATED")

        db.commit()
        db.refresh(shipment)
        return shipment

    except SQLAlchemyError:
        db.rollback()

        # COMPENSATING ACTION: give the reserved stock back
        try:
            undo = call_inventory(
                "release",
                shipment_data.sku,
                shipment_data.quantity
            )
            if undo.status_code != 200:
                logger.error(
                    "Saga rollback failed: could not release %s x %s",
                    shipment_data.quantity, shipment_data.sku
                )
        except HTTPException:
            logger.error(
                "Saga rollback failed: inventory unreachable for %s",
                shipment_data.sku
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
    shipment.origin = shipment_data.origin
    shipment.destination = shipment_data.destination

    db.commit()
    db.refresh(shipment)

    return shipment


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
        response = call_inventory("release", shipment.sku, shipment.quantity)
        ensure_inventory_ok(response, "release")

    elif new_status == "DELIVERED":
        response = call_inventory("fulfil", shipment.sku, shipment.quantity)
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
        response = call_inventory("release", shipment.sku, shipment.quantity)
        ensure_inventory_ok(response, "release")

    db.delete(shipment)
    db.commit()
