from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InventoryCreate(BaseModel):
    product_name: str
    sku: str
    quantity: int = Field(ge=0)


class InventoryUpdate(BaseModel):
    product_name: str
    quantity: int = Field(ge=0)


class InventoryResponse(BaseModel):
    id: int
    product_name: str
    sku: str
    quantity: int
    reserved_quantity: int
    created_at: datetime
    updated_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class QuantityUpdate(BaseModel):
    quantity: int = Field(gt=0)