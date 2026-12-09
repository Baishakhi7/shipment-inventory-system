from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.database import Base


ROLES = ("admin", "staff", "customer")


class User(Base):
    __tablename__ = "users"

    # The database itself refuses any role that isn't one of these three
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'staff', 'customer')",
            name="ck_users_role_valid"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String, nullable=False)

    # Always stored in lowercase, so "Riya@Mail.com" and
    # "riya@mail.com" count as the same account
    email = Column(String, unique=True, index=True, nullable=False)

    # NEVER the real password - only its salted hash (see security.py)
    password_hash = Column(String, nullable=False)

    role = Column(String, nullable=False, default="customer")

    # Lets an admin switch an account off without deleting it
    is_active = Column(Boolean, nullable=False, default=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
