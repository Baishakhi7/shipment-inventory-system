from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import CurrentUser, require_roles
from app.database import SessionLocal
from app.models.inventory import Inventory
from app.schemas.inventory import (
    InventoryCreate,
    InventoryUpdate,
    InventoryResponse,
    QuantityUpdate
)

from app.services.inventory_service import (
    create_inventory_item,
    get_all_inventory,
    get_inventory_by_id,
    get_inventory_by_sku,
    update_inventory,
    add_stock,
    reserve_stock,
    release_stock,
    fulfil_stock,
    delete_inventory
)


router = APIRouter(
    prefix="/inventory",
    tags=["Inventory"]
)


# ------------------------------------------------------------
# WHO MAY DO WHAT
# ------------------------------------------------------------
# admin    -> everything
# staff    -> view stock, restock
# service  -> reserve / release / fulfil by SKU (the Shipment Service)
# customer -> nothing here (customers see their shipments, not the warehouse)

STAFF = require_roles("admin", "staff")
ADMIN = require_roles("admin")
SERVICE = require_roles("service", "admin")


# DATABASE DEPENDENCY
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


# ------------------------------------------------------------
# Small helpers so every endpoint handles "not found" the same way
# ------------------------------------------------------------

def find_by_id_or_404(db: Session, inventory_id: int) -> Inventory:
    inventory = get_inventory_by_id(db, inventory_id)
    if inventory is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    return inventory


def find_by_sku_or_404(db: Session, sku: str) -> Inventory:
    inventory = get_inventory_by_sku(db, sku)
    if inventory is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    return inventory


# Error messages for stock operations that fail their condition.
# 409 Conflict = "your request clashes with the current state of the data"
CONFLICT_MESSAGES = {
    "reserve": "Insufficient available stock",
    "release": "Cannot release more stock than reserved",
    "fulfil": "Cannot fulfil more stock than reserved",
}

STOCK_OPERATIONS = {
    "reserve": reserve_stock,
    "release": release_stock,
    "fulfil": fulfil_stock,
}


def run_stock_operation(db, inventory, action, quantity):
    ok = STOCK_OPERATIONS[action](db, Inventory.id == inventory.id, quantity)
    if not ok:
        raise HTTPException(status_code=409, detail=CONFLICT_MESSAGES[action])
    db.refresh(inventory)
    return inventory


# ============================================================
# CREATE INVENTORY
# ============================================================

@router.post(
    "/",
    response_model=InventoryResponse,
    status_code=status.HTTP_201_CREATED
)
def create_inventory(
    inventory: InventoryCreate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN)
):
    if get_inventory_by_sku(db, inventory.sku) is not None:
        raise HTTPException(status_code=409, detail="SKU already exists")

    return create_inventory_item(db, inventory)


# ============================================================
# GET ALL INVENTORY
# ============================================================

@router.get(
    "/",
    response_model=List[InventoryResponse]
)
def get_inventory(
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF)
):
    return get_all_inventory(db)


# ============================================================
# BY SKU  (used by the Shipment Service)
# IMPORTANT: keep /sku/... routes before /{inventory_id}
# ============================================================

@router.get(
    "/sku/{sku}",
    response_model=InventoryResponse
)
def get_inventory_item_by_sku(
    sku: str,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF)
):
    return find_by_sku_or_404(db, sku)


@router.patch(
    "/sku/{sku}/{action}",
    response_model=InventoryResponse
)
def stock_operation_by_sku(
    sku: str,
    action: str,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(SERVICE)
):
    """
    action = reserve | release | fulfil

    reserve -> set stock aside when a shipment is created
    release -> put it back when a shipment is cancelled
    fulfil  -> stock leaves for good when a shipment is delivered
    """
    if action not in STOCK_OPERATIONS:
        raise HTTPException(status_code=404, detail="Unknown stock action")

    inventory = find_by_sku_or_404(db, sku)
    return run_stock_operation(db, inventory, action, quantity_data.quantity)


# ============================================================
# BY ID  (used by the frontend)
# ============================================================

@router.get(
    "/{inventory_id}",
    response_model=InventoryResponse
)
def get_inventory_item(
    inventory_id: int,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF)
):
    return find_by_id_or_404(db, inventory_id)


@router.put(
    "/{inventory_id}",
    response_model=InventoryResponse
)
def update_inventory_item(
    inventory_id: int,
    inventory_data: InventoryUpdate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN)
):
    inventory = find_by_id_or_404(db, inventory_id)

    result = update_inventory(db, inventory, inventory_data)

    if result is None:
        raise HTTPException(
            status_code=409,
            detail="Quantity cannot be less than reserved quantity"
        )

    return result


@router.patch(
    "/{inventory_id}/add-stock",
    response_model=InventoryResponse
)
def add_inventory_stock(
    inventory_id: int,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF)
):
    inventory = find_by_id_or_404(db, inventory_id)

    add_stock(db, Inventory.id == inventory.id, quantity_data.quantity)
    db.refresh(inventory)

    return inventory


@router.get(
    "/{inventory_id}/availability"
)
def check_inventory_availability(
    inventory_id: int,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF)
):
    inventory = find_by_id_or_404(db, inventory_id)

    return {
        "id": inventory.id,
        "sku": inventory.sku,
        "product_name": inventory.product_name,
        "total_quantity": inventory.quantity,
        "reserved_quantity": inventory.reserved_quantity,
        "available_quantity": inventory.quantity - inventory.reserved_quantity
    }


@router.patch(
    "/{inventory_id}/reserve",
    response_model=InventoryResponse
)
def reserve_inventory_stock(
    inventory_id: int,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN)
):
    inventory = find_by_id_or_404(db, inventory_id)
    return run_stock_operation(db, inventory, "reserve", quantity_data.quantity)


@router.patch(
    "/{inventory_id}/release",
    response_model=InventoryResponse
)
def release_inventory_stock(
    inventory_id: int,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN)
):
    inventory = find_by_id_or_404(db, inventory_id)
    return run_stock_operation(db, inventory, "release", quantity_data.quantity)


@router.delete(
    "/{inventory_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_inventory_item(
    inventory_id: int,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN)
):
    inventory = find_by_id_or_404(db, inventory_id)

    if inventory.reserved_quantity > 0:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete inventory with reserved stock"
        )

    delete_inventory(db, inventory)
    return None
