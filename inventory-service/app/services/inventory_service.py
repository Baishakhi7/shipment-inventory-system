from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.schemas.inventory import (
    InventoryCreate,
    InventoryUpdate,
)


# ============================================================
# WHY THE STOCK FUNCTIONS LOOK LIKE THIS (race conditions)
# ============================================================
# The old way was: READ the row in Python -> CHECK -> WRITE.
# If two orders arrive at the same moment, both READ "1 left",
# both pass the CHECK, both WRITE -> we promised 2 items but had 1.
# This is a RACE CONDITION (overselling).
#
# The new way does CHECK + WRITE inside ONE SQL statement:
#
#   UPDATE inventory
#   SET reserved_quantity = reserved_quantity + 2
#   WHERE sku = 'PHN-CASE'
#     AND quantity - reserved_quantity >= 2;
#
# The database runs it atomically (all at once). While one order is
# updating the row, the row is locked; the second order waits, then
# re-checks the WHERE condition with the fresh numbers. If there's
# no stock left, the WHERE doesn't match, 0 rows change, and we
# know the reservation failed.
#
# result.rowcount = how many rows the UPDATE changed (1 = success, 0 = failed)


def _atomic_update(db: Session, *conditions, **new_values) -> bool:
    """Run one UPDATE ... WHERE ... and report whether a row changed."""
    result = db.execute(
        update(Inventory)
        .where(*conditions)
        .values(**new_values)
    )
    db.commit()
    return result.rowcount == 1


# ============================================================
# CREATE / READ / DELETE
# ============================================================

def create_inventory_item(
    db: Session,
    inventory_data: InventoryCreate
):
    inventory = Inventory(
        product_name=inventory_data.product_name,
        sku=inventory_data.sku,
        quantity=inventory_data.quantity
    )

    db.add(inventory)
    db.commit()
    db.refresh(inventory)

    return inventory


def get_all_inventory(db: Session):
    return db.query(Inventory).order_by(Inventory.id).all()


def get_inventory_by_id(
    db: Session,
    inventory_id: int
):
    return db.query(Inventory).filter(
        Inventory.id == inventory_id
    ).first()


def get_inventory_by_sku(
    db: Session,
    sku: str
):
    return db.query(Inventory).filter(
        Inventory.sku == sku
    ).first()


def delete_inventory(
    db: Session,
    inventory: Inventory
):
    db.delete(inventory)
    db.commit()


# ============================================================
# UPDATE PRODUCT DETAILS
# ============================================================

def update_inventory(
    db: Session,
    inventory: Inventory,
    inventory_data: InventoryUpdate
):
    """
    New total quantity must never drop below what is already reserved.
    Checked inside the UPDATE so a reservation arriving at the same
    moment can't sneak in between the check and the write.
    Returns None if the new quantity is too small.
    """
    ok = _atomic_update(
        db,
        Inventory.id == inventory.id,
        Inventory.reserved_quantity <= inventory_data.quantity,
        product_name=inventory_data.product_name,
        quantity=inventory_data.quantity,
    )
    if not ok:
        return None

    db.refresh(inventory)
    return inventory


# ============================================================
# STOCK OPERATIONS (all atomic)
# ============================================================
# Each takes a "match" condition so the same logic works
# by id (used by the frontend) and by sku (used by the
# Shipment Service).

def add_stock(db: Session, match, quantity: int):
    """
    Restock. Written as quantity = quantity + N in SQL (not in Python)
    so two restocks at once don't overwrite each other
    (the "lost update" problem).
    """
    _atomic_update(
        db,
        match,
        quantity=Inventory.quantity + quantity,
    )


def reserve_stock(db: Session, match, quantity: int) -> bool:
    """Set stock aside for a new shipment, only if enough is free."""
    return _atomic_update(
        db,
        match,
        Inventory.quantity - Inventory.reserved_quantity >= quantity,
        reserved_quantity=Inventory.reserved_quantity + quantity,
    )


def release_stock(db: Session, match, quantity: int) -> bool:
    """Put reserved stock back on the shelf (shipment cancelled)."""
    return _atomic_update(
        db,
        match,
        Inventory.reserved_quantity >= quantity,
        reserved_quantity=Inventory.reserved_quantity - quantity,
    )


def fulfil_stock(db: Session, match, quantity: int) -> bool:
    """
    Shipment delivered: the reserved items leave the warehouse for good.
    Both the total and the reserved amount go down.
    """
    return _atomic_update(
        db,
        match,
        Inventory.reserved_quantity >= quantity,
        Inventory.quantity >= quantity,
        quantity=Inventory.quantity - quantity,
        reserved_quantity=Inventory.reserved_quantity - quantity,
    )
