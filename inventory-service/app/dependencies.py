"""
Shared pieces for every router: the database session and the role guards.

WHO MAY DO WHAT in the Inventory Service
  admin    -> everything
  staff    -> view stock & warehouses, restock
  customer -> view the product catalogue (to place orders)
  service  -> reserve / release / fulfil orders (the Shipment Service)
"""
from app.auth import require_roles
from app.database import SessionLocal


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


ANY_USER = require_roles("admin", "staff", "customer")
STAFF = require_roles("admin", "staff")
ADMIN = require_roles("admin")
SERVICE = require_roles("service", "admin")
