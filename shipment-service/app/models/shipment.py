from sqlalchemy import Column, Integer, String, DateTime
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

    origin = Column(String, nullable=False)

    destination = Column(String, nullable=False)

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