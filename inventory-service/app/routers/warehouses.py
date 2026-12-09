from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.dependencies import ADMIN, STAFF, get_db
from app.schemas.inventory import WarehouseCreate, WarehouseResponse, WarehouseUpdate
from app.services.inventory_service import (
    create_warehouse,
    get_warehouse,
    get_warehouse_by_code,
    list_warehouses,
    update_warehouse,
)


router = APIRouter(prefix="/warehouses", tags=["Warehouses"])


@router.get("/", response_model=List[WarehouseResponse])
def get_warehouses(
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF),
):
    return list_warehouses(db)


@router.post("/", response_model=WarehouseResponse, status_code=status.HTTP_201_CREATED)
def add_warehouse(
    data: WarehouseCreate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN),
):
    if get_warehouse_by_code(db, data.code) is not None:
        raise HTTPException(status_code=409, detail="Warehouse code already exists")
    return create_warehouse(db, data)


@router.put("/{warehouse_id}", response_model=WarehouseResponse)
def edit_warehouse(
    warehouse_id: int,
    data: WarehouseUpdate,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ADMIN),
):
    warehouse = get_warehouse(db, warehouse_id)
    if warehouse is None:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    return update_warehouse(db, warehouse, data)
