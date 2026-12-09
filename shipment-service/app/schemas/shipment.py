from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ShipmentStatus(str, Enum):
    CREATED = "CREATED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class ShipmentCreate(BaseModel):
    customer_name: str = Field(min_length=1)
    origin: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    quantity: int = Field(gt=0)

    # Only used when STAFF create a shipment for an existing customer.
    # For customers it's ignored - we take their id from their token.
    customer_id: int | None = None


class ShipmentUpdate(BaseModel):
    customer_name: str = Field(min_length=1)
    origin: str = Field(min_length=1)
    destination: str = Field(min_length=1)


class ShipmentStatusUpdate(BaseModel):
    status: ShipmentStatus


class ShipmentResponse(BaseModel):
    id: int
    tracking_number: str
    customer_name: str
    customer_id: int | None
    origin: str
    destination: str
    sku: str
    quantity: int
    status: str
    created_at: datetime
    updated_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class StatusHistoryResponse(BaseModel):
    from_status: str | None
    to_status: str
    changed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class PublicTrackingResponse(BaseModel):
    """
    What ANYONE with a tracking number may see (no login).
    Like a courier website: status and route, but not the full
    customer name or what's inside the parcel.
    """
    tracking_number: str
    customer_name: str          # masked, e.g. "R***"
    origin: str
    destination: str
    status: str
    created_at: datetime
    updated_at: datetime | None
