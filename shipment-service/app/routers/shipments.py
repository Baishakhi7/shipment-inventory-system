from typing import List

from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.schemas.shipment import (
    ShipmentCreate,
    ShipmentUpdate,
    ShipmentStatusUpdate,
    ShipmentResponse,
    StatusHistoryResponse
)
from app.services.shipment_service import (
    create_shipment,
    get_all_shipments,
    get_shipment_by_id,
    get_shipment_by_tracking_number,
    update_shipment,
    update_shipment_status,
    delete_shipment
)


router = APIRouter(
    prefix="/shipments",
    tags=["Shipments"]
)


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


# CREATE SHIPMENT
@router.post(
    "/",
    response_model=ShipmentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_new_shipment(
    shipment: ShipmentCreate,
    db: Session = Depends(get_db)
):
    return create_shipment(db, shipment)


# GET ALL SHIPMENTS
@router.get(
    "/",
    response_model=List[ShipmentResponse]
)
def get_all_shipments_route(
    db: Session = Depends(get_db)
):
    return get_all_shipments(db)


# GET SHIPMENT BY ID
@router.get(
    "/{shipment_id}",
    response_model=ShipmentResponse
)
def get_shipment(
    shipment_id: int,
    db: Session = Depends(get_db)
):
    shipment = get_shipment_by_id(db, shipment_id)

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return shipment


# TRACK SHIPMENT
@router.get(
    "/track/{tracking_number}",
    response_model=ShipmentResponse
)
def track_shipment(
    tracking_number: str,
    db: Session = Depends(get_db)
):
    shipment = get_shipment_by_tracking_number(
        db,
        tracking_number
    )

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return shipment


# SHIPMENT STATUS HISTORY (timeline)
@router.get(
    "/{shipment_id}/history",
    response_model=List[StatusHistoryResponse]
)
def get_shipment_history(
    shipment_id: int,
    db: Session = Depends(get_db)
):
    shipment = get_shipment_by_id(db, shipment_id)

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return shipment.history


# TRACKING HISTORY BY TRACKING NUMBER (for the customer timeline)
@router.get(
    "/track/{tracking_number}/history",
    response_model=List[StatusHistoryResponse]
)
def track_shipment_history(
    tracking_number: str,
    db: Session = Depends(get_db)
):
    shipment = get_shipment_by_tracking_number(db, tracking_number)

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return shipment.history


# UPDATE SHIPMENT DETAILS
@router.put(
    "/{shipment_id}",
    response_model=ShipmentResponse
)
def update_shipment_route(
    shipment_id: int,
    shipment_data: ShipmentUpdate,
    db: Session = Depends(get_db)
):
    shipment = get_shipment_by_id(db, shipment_id)

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return update_shipment(
        db,
        shipment,
        shipment_data
    )


# UPDATE SHIPMENT STATUS
@router.patch(
    "/{shipment_id}/status",
    response_model=ShipmentResponse
)
def update_shipment_status_route(
    shipment_id: int,
    status_data: ShipmentStatusUpdate,
    db: Session = Depends(get_db)
):
    shipment = get_shipment_by_id(db, shipment_id)

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return update_shipment_status(
        db,
        shipment,
        status_data
    )


# DELETE SHIPMENT
@router.delete(
    "/{shipment_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_shipment_route(
    shipment_id: int,
    db: Session = Depends(get_db)
):
    shipment = get_shipment_by_id(db, shipment_id)

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    delete_shipment(db, shipment)

    return None