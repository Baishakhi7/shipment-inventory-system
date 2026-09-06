from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import SessionLocal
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
    delete_inventory
)


router = APIRouter(
    prefix="/inventory",
    tags=["Inventory"]
)


# DATABASE DEPENDENCY
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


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
    db: Session = Depends(get_db)
):
    # Prevent duplicate SKU
    existing_item = get_inventory_by_sku(
        db,
        inventory.sku
    )

    if existing_item is not None:
        raise HTTPException(
            status_code=409,
            detail="SKU already exists"
        )

    return create_inventory_item(
        db,
        inventory
    )


# ============================================================
# GET ALL INVENTORY
# ============================================================

@router.get(
    "/",
    response_model=List[InventoryResponse]
)
def get_inventory(
    db: Session = Depends(get_db)
):
    return get_all_inventory(db)


# ============================================================
# GET INVENTORY BY SKU
# ============================================================

# IMPORTANT:
# Keep this before /{inventory_id}

@router.get(
    "/sku/{sku}",
    response_model=InventoryResponse
)
def get_inventory_item_by_sku(
    sku: str,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_sku(
        db,
        sku
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    return inventory


# ============================================================
# GET INVENTORY BY ID
# ============================================================

@router.get(
    "/{inventory_id}",
    response_model=InventoryResponse
)
def get_inventory_item(
    inventory_id: int,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_id(
        db,
        inventory_id
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    return inventory


# ============================================================
# UPDATE INVENTORY DETAILS
# ============================================================

@router.put(
    "/{inventory_id}",
    response_model=InventoryResponse
)
def update_inventory_item(
    inventory_id: int,
    inventory_data: InventoryUpdate,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_id(
        db,
        inventory_id
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    # Don't allow total quantity to become
    # smaller than already reserved quantity
    if inventory_data.quantity < inventory.reserved_quantity:
        raise HTTPException(
            status_code=400,
            detail=(
                "Quantity cannot be less than "
                "reserved quantity"
            )
        )

    return update_inventory(
        db,
        inventory,
        inventory_data
    )


# ============================================================
# ADD STOCK
# ============================================================

@router.patch(
    "/{inventory_id}/add-stock",
    response_model=InventoryResponse
)
def add_inventory_stock(
    inventory_id: int,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_id(
        db,
        inventory_id
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    return add_stock(
        db,
        inventory,
        quantity_data
    )


# ============================================================
# CHECK AVAILABLE STOCK
# ============================================================

@router.get(
    "/{inventory_id}/availability"
)
def check_inventory_availability(
    inventory_id: int,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_id(
        db,
        inventory_id
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    available_quantity = (
        inventory.quantity
        - inventory.reserved_quantity
    )

    return {
        "id": inventory.id,
        "sku": inventory.sku,
        "product_name": inventory.product_name,
        "total_quantity": inventory.quantity,
        "reserved_quantity": inventory.reserved_quantity,
        "available_quantity": available_quantity
    }


# ============================================================
# RESERVE STOCK BY ID
# ============================================================

@router.patch(
    "/{inventory_id}/reserve",
    response_model=InventoryResponse
)
def reserve_inventory_stock(
    inventory_id: int,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_id(
        db,
        inventory_id
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    result = reserve_stock(
        db,
        inventory,
        quantity_data
    )

    if result is None:
        raise HTTPException(
            status_code=400,
            detail="Insufficient available stock"
        )

    return result


# ============================================================
# RESERVE STOCK BY SKU
# ============================================================

# THIS IS IMPORTANT FOR MICROSERVICE COMMUNICATION

@router.patch(
    "/sku/{sku}/reserve",
    response_model=InventoryResponse
)
def reserve_inventory_by_sku(
    sku: str,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_sku(
        db,
        sku
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    result = reserve_stock(
        db,
        inventory,
        quantity_data
    )

    if result is None:
        raise HTTPException(
            status_code=400,
            detail="Insufficient available stock"
        )

    return result


# ============================================================
# RELEASE STOCK
# ============================================================

@router.patch(
    "/{inventory_id}/release",
    response_model=InventoryResponse
)
def release_inventory_stock(
    inventory_id: int,
    quantity_data: QuantityUpdate,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_id(
        db,
        inventory_id
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    result = release_stock(
        db,
        inventory,
        quantity_data
    )

    if result is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Cannot release more stock "
                "than reserved"
            )
        )

    return result


# ============================================================
# DELETE INVENTORY
# ============================================================

@router.delete(
    "/{inventory_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_inventory_item(
    inventory_id: int,
    db: Session = Depends(get_db)
):
    inventory = get_inventory_by_id(
        db,
        inventory_id
    )

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory item not found"
        )

    # Don't delete if stock is reserved
    if inventory.reserved_quantity > 0:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete inventory with reserved stock"
        )

    delete_inventory(
        db,
        inventory
    )

    return None