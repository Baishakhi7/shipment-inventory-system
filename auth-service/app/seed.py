"""
Creates the first admin account when the service starts.

Problem: only an admin can create staff/admin accounts - so who
creates the FIRST admin? Answer: this script, using ADMIN_EMAIL and
ADMIN_PASSWORD from the .env file. If that admin already exists,
it does nothing.
"""
import logging
import os

from app.database import SessionLocal
from app.models.user import User
from app.security import hash_password


logger = logging.getLogger(__name__)


def seed_admin() -> None:
    email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD") or ""

    if not email or not password:
        logger.warning("ADMIN_EMAIL/ADMIN_PASSWORD not set - no admin created")
        return

    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == email).first() is None:
            db.add(User(
                name="Admin",
                email=email,
                password_hash=hash_password(password),
                role="admin",
            ))
            db.commit()
            logger.warning("Created admin account %s", email)
    finally:
        db.close()


if __name__ == "__main__":
    seed_admin()
