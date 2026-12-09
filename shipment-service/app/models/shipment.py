from sqlalchemy import CheckConstraint, Column, Integer, String, DateTime, ForeignKey, Text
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

    # Where to email status updates (from the customer's login).
    # (Added by migration 0004.)
    customer_email = Column(String, nullable=True)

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


class OutboxEvent(Base):
    """
    THE OUTBOX PATTERN

    Problem ("dual write"): when a shipment is delivered we must do TWO
    things - save the new status in our database AND tell other services
    (send a message to Redis). If we save, then crash before sending,
    the other services never hear about it. If we send first and the save
    fails, they hear about something that never happened.

    Fix: we don't send directly. We write the message into THIS table in
    the SAME database transaction as the status change. Both are saved,
    or neither is. A separate process (app/outbox_relay.py) reads this
    table and sends the messages to Redis, then marks them published.

    If Redis is down, events simply wait here until it's back.
    """

    __tablename__ = "outbox_events"

    id = Column(Integer, primary_key=True, index=True)

    # Unique id of the event itself; consumers use it to spot duplicates
    event_id = Column(String, unique=True, nullable=False, index=True)

    event_type = Column(String, nullable=False)

    # The full event as JSON text
    payload = Column(Text, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # NULL = not sent yet
    published_at = Column(DateTime(timezone=True), nullable=True, index=True)
