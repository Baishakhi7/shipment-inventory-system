from sqlalchemy import CheckConstraint, Column, Integer, String, DateTime
from sqlalchemy.sql import func

from app.database import Base


class Inventory(Base):
    __tablename__ = "inventory"

    # Safety rules enforced by the DATABASE itself.
    # Even if a bug in our Python code tried to save negative stock,
    # or reserve more than we have, PostgreSQL would refuse.
    # (Added by migration 0002 - see migrations/versions/)
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_inventory_quantity_non_negative"),
        CheckConstraint("reserved_quantity >= 0", name="ck_inventory_reserved_non_negative"),
        CheckConstraint("reserved_quantity <= quantity", name="ck_inventory_reserved_within_stock"),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    product_name = Column(
        String,
        nullable=False
    )

    sku = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    quantity = Column(
        Integer,
        nullable=False,
        default=0
    )

    reserved_quantity = Column(
        Integer,
        nullable=False,
        default=0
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