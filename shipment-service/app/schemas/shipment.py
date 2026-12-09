from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ShipmentStatus(str, Enum):
    CREATED = "CREATED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class ItemIn(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    quantity: int = Field(gt=0, le=10_000)


class ShipmentCreate(BaseModel):
    """
    No "origin" any more: the Inventory Service picks the warehouse that
    has all the items, and the origin becomes that warehouse's city.
    """
    customer_name: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    items: list[ItemIn] = Field(min_length=1, max_length=20)

    # Only used when STAFF create a shipment for someone: where to send
    # status emails. Customers' own email comes from their login.
    customer_email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    # Only used when STAFF create a shipment for an existing customer.
    # For customers it's ignored - we take their id from their token.
    customer_id: int | None = None


    @field_validator("items")
    @classmethod
    def no_duplicate_skus(cls, items):
        skus = [item.sku for item in items]
        if len(skus) != len(set(skus)):
            raise ValueError("Each SKU may appear only once - combine the quantities")
        return items


class ShipmentUpdate(BaseModel):
    customer_name: str = Field(min_length=1)
    destination: str = Field(min_length=1)


class ShipmentStatusUpdate(BaseModel):
    status: ShipmentStatus


class ShipmentItemResponse(BaseModel):
    sku: str
    product_name: str | None
    quantity: int

    model_config = ConfigDict(from_attributes=True)


class ShipmentResponse(BaseModel):
    id: int
    tracking_number: str
    customer_name: str
    customer_id: int | None
    origin: str
    destination: str
    warehouse_code: str | None
    items: list[ShipmentItemResponse]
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
