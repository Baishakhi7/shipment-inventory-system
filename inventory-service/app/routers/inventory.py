"""Stock rows: one product in one warehouse."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.dependencies import ADMIN, STAFF, get_db
from app.models.inventory import Stock
from app.schemas.inventory import (
    QuantityUpdate,
    StockCreate,
    StockResponse,
    StockSetQuantity,
)
from app.services.inventory_service import (
    add_stock,
    create_stock,
    delete_stock,
    get_stock,
    get_warehouse_by_code,
    list_stock,
    low_stock,
    set_quantity,
    stock_to_dict,
)


router = APIRouter(prefix="/inventory", tags=["Stock"])


def find_stock_or_404(db: Session, stock_id: int) -> Stock:
    stock = get_stock(db, stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail="Stock item not found")
    return stock


# LIST STOCK (optionally for one warehouse: /inventory/?warehouse=HYD)
@router.get("/", response_model=List[StockResponse])
def get_inventory(
    warehouse: str | None = None,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF),
):
    return list_stock(db, warehouse)


# PUT A PRODUCT INTO A WAREHOUSE (creates the product if the SKU is new)
@router.post("/", response_model=StockResponse, status_code=status.HTTP_201_CREATED)
def create_inventory(
    data: StockCreate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN),
):
    warehouse = get_warehouse_by_code(db, data.warehouse_code)
    if warehouse is None:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    stock = create_stock(db, data, warehouse)
    if stock is None:
        raise HTTPException(
            status_code=409,
            detail=f"{data.sku} is already stocked in {warehouse.code} - use add-stock instead",
        )
    return stock_to_dict(stock)


# LOW STOCK ALERTS (keep this BEFORE /{stock_id})
@router.get("/low-stock", response_model=List[StockResponse])
def get_low_stock(
    threshold: int = 5,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF),
):
    return low_stock(db, threshold)


@router.get("/{stock_id}", response_model=StockResponse)
def get_inventory_item(
    stock_id: int,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF),
):
    return stock_to_dict(find_stock_or_404(db, stock_id))


# RESTOCK (+N)
@router.patch("/{stock_id}/add-stock", response_model=StockResponse)
def add_inventory_stock(
    stock_id: int,
    data: QuantityUpdate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF),
):
    stock = add_stock(db, find_stock_or_404(db, stock_id), data.quantity)
    return stock_to_dict(stock)


# SET THE TOTAL (e.g. after a stock count)
@router.put("/{stock_id}", response_model=StockResponse)
def set_inventory_quantity(
    stock_id: int,
    data: StockSetQuantity,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN),
):
    stock = set_quantity(db, find_stock_or_404(db, stock_id), data.quantity)
    if stock is None:
        raise HTTPException(
            status_code=409,
            detail="Quantity cannot be less than reserved quantity",
        )
    return stock_to_dict(stock)


@router.delete("/{stock_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inventory_item(
    stock_id: int,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN),
):
    stock = find_stock_or_404(db, stock_id)
    if stock.reserved_quantity > 0:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete stock that is reserved for orders",
        )
    delete_stock(db, stock)
    return None
