from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ============================================================
# WAREHOUSES
# ============================================================

class WarehouseCreate(BaseModel):
    code: str = Field(min_length=2, max_length=10, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    city: str = Field(min_length=1, max_length=100)

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, value: str) -> str:
        return value.upper()


class WarehouseUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    city: str = Field(min_length=1, max_length=100)


class WarehouseResponse(BaseModel):
    id: int
    code: str
    name: str
    city: str

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# PRODUCT CATALOGUE (what customers can order)
# ============================================================

class ProductResponse(BaseModel):
    sku: str
    name: str
    available: int      # free stock across ALL warehouses


# ============================================================
# STOCK (one product in one warehouse)
# ============================================================

class StockCreate(BaseModel):
    """
    Put a product into a warehouse. If the SKU is new, the product is
    created too (with this name).
    """
    sku: str = Field(min_length=1, max_length=64)
    product_name: str = Field(min_length=1, max_length=200)
    warehouse_code: str = Field(min_length=2, max_length=10)
    quantity: int = Field(ge=0)


class StockSetQuantity(BaseModel):
    quantity: int = Field(ge=0)


class QuantityUpdate(BaseModel):
    quantity: int = Field(gt=0)


class StockResponse(BaseModel):
    id: int
    sku: str
    product_name: str
    warehouse_code: str
    warehouse_city: str
    quantity: int
    reserved_quantity: int
    available: int
    updated_at: datetime | None


# ============================================================
# ALLOCATION (used by the Shipment Service)
# ============================================================

class OrderItem(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    quantity: int = Field(gt=0, le=10_000)


def _no_duplicate_skus(items: list[OrderItem]) -> list[OrderItem]:
    skus = [item.sku for item in items]
    if len(skus) != len(set(skus)):
        raise ValueError("Each SKU may appear only once - combine the quantities")
    return items


class ReserveRequest(BaseModel):
    """Find ONE warehouse that has all items, and set them aside."""
    destination: str | None = None
    items: list[OrderItem] = Field(min_length=1, max_length=20)

    _check_items = field_validator("items")(_no_duplicate_skus)


class WarehouseItemsRequest(BaseModel):
    """Release or fulfil items previously reserved at a warehouse."""
    warehouse_code: str
    items: list[OrderItem] = Field(min_length=1, max_length=20)

    _check_items = field_validator("items")(_no_duplicate_skus)


class AllocatedItem(BaseModel):
    sku: str
    product_name: str
    quantity: int


class AllocationResponse(BaseModel):
    warehouse: WarehouseResponse
    items: list[AllocatedItem]
