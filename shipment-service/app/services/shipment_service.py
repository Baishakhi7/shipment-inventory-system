import os
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.shipment import Shipment
from app.schemas.shipment import (
    ShipmentCreate,
    ShipmentUpdate,
    ShipmentStatusUpdate
)


# ============================================================
# CONFIGURATION
# ============================================================

INVENTORY_SERVICE_URL = os.getenv(
    "INVENTORY_SERVICE_URL",
    "http://localhost:8001"
)


# ============================================================
# CREATE SHIPMENT
# ============================================================

def create_shipment(
    db: Session,
    shipment_data: ShipmentCreate
):
    """
    Create a shipment after successfully
    reserving inventory.
    """

    # --------------------------------------------------------
    # 1. Reserve inventory
    # --------------------------------------------------------

    try:
        response = httpx.patch(
            f"{INVENTORY_SERVICE_URL}/inventory/sku/"
            f"{shipment_data.sku}/reserve",
            json={
                "quantity": shipment_data.quantity
            },
            timeout=5.0
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Inventory service unavailable"
        )

    # --------------------------------------------------------
    # 2. Handle Inventory Service response
    # --------------------------------------------------------

    if response.status_code == 404:
        raise HTTPException(
            status_code=404,
            detail="Product SKU not found"
        )

    if response.status_code == 400:
        raise HTTPException(
            status_code=400,
            detail="Insufficient inventory"
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail="Inventory service error"
        )

    # --------------------------------------------------------
    # 3. Generate tracking number
    # --------------------------------------------------------

    tracking_number = (
        f"SHP-{uuid4().hex[:8].upper()}"
    )

    # --------------------------------------------------------
    # 4. Create shipment record
    # --------------------------------------------------------

    shipment = Shipment(
        tracking_number=tracking_number,
        customer_name=shipment_data.customer_name,
        origin=shipment_data.origin,
        destination=shipment_data.destination
    )

    db.add(shipment)
    db.commit()
    db.refresh(shipment)

    return shipment


# ============================================================
# GET ALL SHIPMENTS
# ============================================================

def get_all_shipments(db: Session):
    return db.query(Shipment).all()


# ============================================================
# GET SHIPMENT BY ID
# ============================================================

def get_shipment_by_id(
    db: Session,
    shipment_id: int
):
    return db.query(Shipment).filter(
        Shipment.id == shipment_id
    ).first()


# ============================================================
# GET SHIPMENT BY TRACKING NUMBER
# ============================================================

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
    shipment.customer_name = (
        shipment_data.customer_name
    )

    shipment.origin = (
        shipment_data.origin
    )

    shipment.destination = (
        shipment_data.destination
    )

    db.commit()
    db.refresh(shipment)

    return shipment


# ============================================================
# UPDATE SHIPMENT STATUS
# ============================================================

def update_shipment_status(
    db: Session,
    shipment: Shipment,
    status_data: ShipmentStatusUpdate
):
    """
    Update shipment status while enforcing
    forward-only status transitions.
    """

    status_order = {
        "CREATED": 0,
        "PICKED_UP": 1,
        "IN_TRANSIT": 2,
        "OUT_FOR_DELIVERY": 3,
        "DELIVERED": 4
    }

    current_status = shipment.status

    # Pydantic Enum → string value
    new_status = status_data.status.value

    # --------------------------------------------------------
    # Same status
    # --------------------------------------------------------

    if new_status == current_status:
        return shipment

    # --------------------------------------------------------
    # Invalid backward transition
    # --------------------------------------------------------

    if status_order[new_status] < status_order[current_status]:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid status transition: "
                f"{current_status} -> {new_status}"
            )
        )

    # --------------------------------------------------------
    # Update status
    # --------------------------------------------------------

    shipment.status = new_status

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
    db.delete(shipment)
    db.commit()