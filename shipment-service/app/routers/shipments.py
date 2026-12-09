from typing import List

from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session

from app import rate_limit
from app.auth import CurrentUser, require_roles
from app.database import SessionLocal
from app.models.shipment import Shipment
from app.schemas.shipment import (
    PublicTrackingResponse,
    ShipmentCreate,
    ShipmentUpdate,
    ShipmentStatusUpdate,
    ShipmentResponse,
    StatusHistoryResponse
)
from app.services.shipment_service import (
    can_view,
    create_shipment,
    get_all_shipments,
    get_shipment_by_id,
    get_shipment_by_tracking_number,
    mask_name,
    update_shipment,
    update_shipment_status,
    delete_shipment
)


router = APIRouter(
    prefix="/shipments",
    tags=["Shipments"]
)


# ------------------------------------------------------------
# WHO MAY DO WHAT
# ------------------------------------------------------------
# admin    -> everything
# staff    -> create, view all, edit, move status
# customer -> create for themselves, view & cancel their OWN shipments
# anyone   -> public tracking by tracking number (limited details)

ANY_USER = require_roles("admin", "staff", "customer")

# At most 30 new orders per user per minute (stops scripts/bots
# from reserving all the stock)
ORDER_LIMIT = 30
ORDER_WINDOW_SECONDS = 60
STAFF = require_roles("admin", "staff")
ADMIN = require_roles("admin")


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def find_visible_shipment(db: Session, shipment_id: int, user: CurrentUser) -> Shipment:
    """
    Returns the shipment if this user is allowed to see it.

    A customer asking for someone else's shipment gets 404, not 403.
    403 would confirm "this shipment exists, it's just not yours",
    which leaks information. 404 reveals nothing.
    """
    shipment = get_shipment_by_id(db, shipment_id)

    if shipment is None or not can_view(user, shipment):
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return shipment


def find_by_tracking_or_404(db: Session, tracking_number: str) -> Shipment:
    shipment = get_shipment_by_tracking_number(db, tracking_number)

    if shipment is None:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return shipment


# CREATE SHIPMENT
@router.post(
    "/",
    response_model=ShipmentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_new_shipment(
    shipment: ShipmentCreate,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(ANY_USER)
):
    rate_limit.hit(
        "create-shipment", user.id, ORDER_LIMIT, ORDER_WINDOW_SECONDS,
        "Too many orders in a short time, please wait a minute",
    )
    return create_shipment(db, shipment, user)


# GET ALL SHIPMENTS (customers: only their own)
@router.get(
    "/",
    response_model=List[ShipmentResponse]
)
def get_all_shipments_route(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(ANY_USER)
):
    return get_all_shipments(db, user)


# GET SHIPMENT BY ID
@router.get(
    "/{shipment_id}",
    response_model=ShipmentResponse
)
def get_shipment(
    shipment_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(ANY_USER)
):
    return find_visible_shipment(db, shipment_id, user)


# PUBLIC TRACKING (no login needed)
@router.get(
    "/track/{tracking_number}",
    response_model=PublicTrackingResponse
)
def track_shipment(
    tracking_number: str,
    db: Session = Depends(get_db)
):
    shipment = find_by_tracking_or_404(db, tracking_number)

    return PublicTrackingResponse(
        tracking_number=shipment.tracking_number,
        customer_name=mask_name(shipment.customer_name),
        origin=shipment.origin,
        destination=shipment.destination,
        status=shipment.status,
        created_at=shipment.created_at,
        updated_at=shipment.updated_at,
    )


# SHIPMENT STATUS HISTORY (timeline)
@router.get(
    "/{shipment_id}/history",
    response_model=List[StatusHistoryResponse]
)
def get_shipment_history(
    shipment_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(ANY_USER)
):
    return find_visible_shipment(db, shipment_id, user).history


# PUBLIC TRACKING HISTORY (no login needed)
@router.get(
    "/track/{tracking_number}/history",
    response_model=List[StatusHistoryResponse]
)
def track_shipment_history(
    tracking_number: str,
    db: Session = Depends(get_db)
):
    return find_by_tracking_or_404(db, tracking_number).history


# UPDATE SHIPMENT DETAILS (staff)
@router.put(
    "/{shipment_id}",
    response_model=ShipmentResponse
)
def update_shipment_route(
    shipment_id: int,
    shipment_data: ShipmentUpdate,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(STAFF)
):
    shipment = find_visible_shipment(db, shipment_id, user)
    return update_shipment(db, shipment, shipment_data)


# UPDATE SHIPMENT STATUS (staff; customers may only cancel their own)
@router.patch(
    "/{shipment_id}/status",
    response_model=ShipmentResponse
)
def update_shipment_status_route(
    shipment_id: int,
    status_data: ShipmentStatusUpdate,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(ANY_USER)
):
    shipment = find_visible_shipment(db, shipment_id, user)
    return update_shipment_status(db, shipment, status_data, user)


# DELETE SHIPMENT (admin)
@router.delete(
    "/{shipment_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_shipment_route(
    shipment_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(ADMIN)
):
    shipment = find_visible_shipment(db, shipment_id, user)
    delete_shipment(db, shipment)
    return None
