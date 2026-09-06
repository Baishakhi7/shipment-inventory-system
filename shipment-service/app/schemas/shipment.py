from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ShipmentStatus(str, Enum):
    CREATED = "CREATED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"


class ShipmentCreate(BaseModel):
    customer_name: str
    origin: str
    destination: str
    sku: str
    quantity: int = Field(gt=0)


class ShipmentUpdate(BaseModel):
    customer_name: str
    origin: str
    destination: str


class ShipmentStatusUpdate(BaseModel):
    status: ShipmentStatus


class ShipmentResponse(BaseModel):
    id: int
    tracking_number: str
    customer_name: str
    origin: str
    destination: str
    status: str
    created_at: datetime
    updated_at: datetime | None

    model_config = ConfigDict(from_attributes=True)