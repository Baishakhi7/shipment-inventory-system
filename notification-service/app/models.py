from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.database import Base


class Notification(Base):
    """
    One row per email sent. event_id is UNIQUE, so if Redis delivers the
    same event twice, the second insert fails and no second email goes out.
    """

    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)

    event_id = Column(String, unique=True, nullable=False, index=True)

    tracking_number = Column(String, nullable=False, index=True)

    recipient = Column(String, nullable=False)

    subject = Column(String, nullable=False)

    sent_at = Column(DateTime(timezone=True), server_default=func.now())
