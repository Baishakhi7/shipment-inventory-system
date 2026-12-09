from sqlalchemy import CheckConstraint, Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True, index=True)

    tracking_number = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    customer_name = Column(String, nullable=False)

    # The customer's user id (from the Auth Service), so customers
    # only ever see their own shipments. Empty for shipments that
    # staff create for someone without an account.
    # (Added by migration 0002.)
    customer_id = Column(Integer, nullable=True, index=True)

    origin = Column(String, nullable=False)

    destination = Column(String, nullable=False)

    # Which warehouse is shipping this order (chosen by the Inventory
    # Service). Needed later to release or fulfil the stock there.
    # origin = that warehouse's city.  (Added by migration 0003.)
    warehouse_code = Column(String, nullable=True, index=True)

    status = Column(
        String,
        nullable=False,
        default="CREATED"
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    # One shipment has MANY history rows (one-to-many).
    # cascade="all, delete-orphan" -> deleting a shipment
    # also deletes its history rows.
    # One shipment has MANY items (one-to-many), e.g.
    # 2 x Phone Case + 1 x USB Charger
    items = relationship(
        "ShipmentItem",
        back_populates="shipment",
        cascade="all, delete-orphan",
        order_by="ShipmentItem.id"
    )

    history = relationship(
        "ShipmentStatusHistory",
        back_populates="shipment",
        cascade="all, delete-orphan",
        order_by="ShipmentStatusHistory.id"
    )


class ShipmentStatusHistory(Base):
    """
    Audit trail: one row every time a shipment's status changes.
    Like the "Shipped 10:42 AM, Out for delivery 8:15 AM"
    timeline on Amazon.
    """

    __tablename__ = "shipment_status_history"

    id = Column(Integer, primary_key=True, index=True)

    shipment_id = Column(
        Integer,
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # None for the very first row (shipment just created)
    from_status = Column(String, nullable=True)

    to_status = Column(String, nullable=False)

    changed_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    shipment = relationship(
        "Shipment",
        back_populates="history"
    )


class ShipmentItem(Base):
    """One line of an order: which product, how many."""

    __tablename__ = "shipment_items"

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_shipment_items_quantity_positive"),
    )

    id = Column(Integer, primary_key=True, index=True)

    shipment_id = Column(
        Integer,
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    sku = Column(String, nullable=False, index=True)

    # A copy of the product name AT THE TIME OF ORDER (like on an invoice).
    # If the product is renamed later, old orders still show what was bought.
    product_name = Column(String, nullable=True)

    quantity = Column(Integer, nullable=False)

    shipment = relationship("Shipment", back_populates="items")
