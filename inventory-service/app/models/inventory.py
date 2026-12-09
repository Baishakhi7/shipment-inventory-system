"""
Inventory data model - three tables:

  warehouses   one row per warehouse        (HYD - Hyderabad, PUN - Pune ...)
  products     the catalogue, one per SKU   (PHN-CASE - Phone Case ...)
  stock        how many of a product sit in a warehouse

  products 1 ---- * stock * ---- 1 warehouses

"stock" is the link between the other two (a many-to-many relationship
with extra columns). A product can be in many warehouses, and a warehouse
holds many products - but each (product, warehouse) pair appears ONCE.

(Before migration 0003 everything lived in one "inventory" table, which
could only describe a single warehouse.)
"""
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Warehouse(Base):
    __tablename__ = "warehouses"

    id = Column(Integer, primary_key=True, index=True)

    # Short code used everywhere else, e.g. "HYD"
    code = Column(String, unique=True, index=True, nullable=False)

    name = Column(String, nullable=False)

    # Used to pick the warehouse nearest the customer
    city = Column(String, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    stock = relationship("Stock", back_populates="warehouse")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)

    sku = Column(String, unique=True, index=True, nullable=False)

    name = Column(String, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    stock = relationship("Stock", back_populates="product")


class Stock(Base):
    __tablename__ = "stock"

    __table_args__ = (
        # Each product appears at most once per warehouse
        UniqueConstraint("product_id", "warehouse_id", name="uq_stock_product_warehouse"),

        # Safety rules enforced by the DATABASE itself (see migration 0002/0003)
        CheckConstraint("quantity >= 0", name="ck_stock_quantity_non_negative"),
        CheckConstraint("reserved_quantity >= 0", name="ck_stock_reserved_non_negative"),
        CheckConstraint("reserved_quantity <= quantity", name="ck_stock_reserved_within_stock"),
    )

    id = Column(Integer, primary_key=True, index=True)

    product_id = Column(
        Integer,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    warehouse_id = Column(
        Integer,
        ForeignKey("warehouses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    quantity = Column(Integer, nullable=False, default=0)

    reserved_quantity = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    product = relationship("Product", back_populates="stock")
    warehouse = relationship("Warehouse", back_populates="stock")

    @property
    def available(self) -> int:
        return self.quantity - self.reserved_quantity


class ProcessedEvent(Base):
    """
    Every event the Inventory Worker has already applied.

    Events can arrive twice. Before changing stock, the worker inserts
    the event_id here - in the SAME transaction as the stock change.
    event_id is the PRIMARY KEY, so a second insert of the same id fails,
    and the duplicate is skipped. Stock is changed exactly once.
    """

    __tablename__ = "processed_events"

    event_id = Column(String, primary_key=True)

    event_type = Column(String, nullable=False)

    processed_at = Column(DateTime(timezone=True), server_default=func.now())
