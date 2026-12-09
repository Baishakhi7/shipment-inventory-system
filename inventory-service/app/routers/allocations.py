"""
Called by the Shipment Service (with its service token).

  POST /allocations/reserve  -> pick a warehouse, set all items aside
  POST /allocations/release  -> order cancelled, put items back
  POST /allocations/fulfil   -> order delivered, items leave for good

Each is ALL-OR-NOTHING: either every item is changed, or none.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.dependencies import SERVICE, get_db
from app.schemas.inventory import (
    AllocationResponse,
    ReserveRequest,
    WarehouseItemsRequest,
)
from app.services.allocation_service import (
    NotEnoughStock,
    UnknownProducts,
    UnknownWarehouse,
    fulfil_order,
    release_order,
    reserve_order,
)


router = APIRouter(prefix="/allocations", tags=["Allocations (service only)"])


def to_response(warehouse, lines) -> dict:
    return {
        "warehouse": warehouse,
        "items": [
            {"sku": product.sku, "product_name": product.name, "quantity": quantity}
            for product, quantity in lines
        ],
    }


def run(operation, *args):
    """Turn the service's exceptions into HTTP errors."""
    try:
        return to_response(*operation(*args))
    except UnknownProducts as error:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown product(s): {', '.join(error.skus)}",
        )
    except UnknownWarehouse:
        raise HTTPException(status_code=404, detail="Warehouse not found")


@router.post("/reserve", response_model=AllocationResponse)
def reserve(
    data: ReserveRequest,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(SERVICE),
):
    try:
        return run(reserve_order, db, data.items, data.destination)
    except NotEnoughStock:
        raise HTTPException(
            status_code=409,
            detail="No single warehouse has all of these items in stock",
        )


@router.post("/release", response_model=AllocationResponse)
def release(
    data: WarehouseItemsRequest,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(SERVICE),
):
    try:
        return run(release_order, db, data.warehouse_code, data.items)
    except NotEnoughStock:
        raise HTTPException(status_code=409, detail="Cannot release more than is reserved")


@router.post("/fulfil", response_model=AllocationResponse)
def fulfil(
    data: WarehouseItemsRequest,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(SERVICE),
):
    try:
        return run(fulfil_order, db, data.warehouse_code, data.items)
    except NotEnoughStock:
        raise HTTPException(status_code=409, detail="Cannot fulfil more than is reserved")
