"""
ALLOCATION: which warehouse ships an order, and setting its stock aside.

An order has several items, e.g. 2 x Phone Case + 1 x Charger.
We ship it from ONE warehouse (one parcel), so we need a warehouse
that has ALL the items.

Steps for reserve_order():
  1. Look up the products. Unknown SKU -> error.
  2. Find CANDIDATE warehouses that seem to have enough of everything
     (a quick read, no locks). Put the one in the customer's city first.
  3. Try to reserve at the first candidate, all items together in ONE
     transaction:
        - every item uses the race-safe   UPDATE ... WHERE available >= qty
        - if ANY item fails -> ROLLBACK, so the items reserved a moment
          ago are put back automatically (all-or-nothing)
        - if all succeed -> COMMIT
  4. If that warehouse failed (someone bought the stock in the meantime),
     try the next candidate.

WHY ITEMS ARE ALWAYS LOCKED IN THE SAME ORDER (deadlocks)
  The UPDATE locks each stock row until COMMIT/ROLLBACK.
  Order A locks Phone Case, then wants Charger.
  Order B locks Charger,   then wants Phone Case.
  Each waits for the other forever = DEADLOCK.
  Fix: always lock rows in the same order (sorted by product id).
  Then B also starts with Phone Case, waits for A to finish, and
  nobody gets stuck.
"""
from sqlalchemy import case, update
from sqlalchemy.orm import Session

from app.cache import invalidate_catalogue
from app.models.inventory import Product, Stock, Warehouse
from app.schemas.inventory import OrderItem


class UnknownProducts(Exception):
    def __init__(self, skus):
        self.skus = skus


class UnknownWarehouse(Exception):
    pass


class NotEnoughStock(Exception):
    pass


# ------------------------------------------------------------
# helpers
# ------------------------------------------------------------

def _load_products(db: Session, items: list[OrderItem]) -> dict[str, Product]:
    skus = [item.sku for item in items]
    products = {p.sku: p for p in db.query(Product).filter(Product.sku.in_(skus))}
    missing = sorted(set(skus) - set(products))
    if missing:
        raise UnknownProducts(missing)
    return products


def _lines_in_lock_order(items, products):
    """[(product, quantity), ...] sorted by product id -> same lock order every time."""
    return sorted(
        ((products[item.sku], item.quantity) for item in items),
        key=lambda line: line[0].id,
    )


def _apply_to_all(db: Session, warehouse_id: int, lines, condition, new_values, commit=True) -> bool:
    """
    Run one atomic UPDATE per line inside ONE transaction.
    All succeed -> COMMIT -> True.   Any fails -> ROLLBACK -> False.

    commit=False: leave the transaction open so the caller can save
    something else in the SAME transaction (the event worker records
    "I processed event X" together with the stock change).
    """
    try:
        for product, quantity in lines:
            result = db.execute(
                update(Stock)
                .where(
                    Stock.product_id == product.id,
                    Stock.warehouse_id == warehouse_id,
                    condition(quantity),
                )
                .values(**new_values(quantity))
            )
            if result.rowcount != 1:
                db.rollback()       # undo the lines already done
                return False
        if commit:
            db.commit()
            invalidate_catalogue()
        return True
    except Exception:
        db.rollback()
        raise


def _candidate_warehouses(db: Session, lines, destination: str | None) -> list[Warehouse]:
    """
    Warehouses that (right now) hold enough of EVERY line.
    Same-city warehouse first, then the rest by code.
    This read takes no locks - the real check happens in _apply_to_all.
    """
    needed = {product.id: quantity for product, quantity in lines}

    rows = (
        db.query(Stock.warehouse_id, Stock.product_id,
                 Stock.quantity - Stock.reserved_quantity)
        .filter(Stock.product_id.in_(needed))
        .all()
    )

    enough_per_warehouse: dict[int, int] = {}
    for warehouse_id, product_id, available in rows:
        if available >= needed[product_id]:
            enough_per_warehouse[warehouse_id] = enough_per_warehouse.get(warehouse_id, 0) + 1

    ids = [w for w, count in enough_per_warehouse.items() if count == len(needed)]
    if not ids:
        return []

    same_city_first = case(
        (Warehouse.city.ilike((destination or "").strip()), 0),
        else_=1,
    )
    return (
        db.query(Warehouse)
        .filter(Warehouse.id.in_(ids))
        .order_by(same_city_first, Warehouse.code)
        .all()
    )


# ------------------------------------------------------------
# public operations
# ------------------------------------------------------------

def reserve_order(db: Session, items: list[OrderItem], destination: str | None):
    products = _load_products(db, items)
    lines = _lines_in_lock_order(items, products)

    for warehouse in _candidate_warehouses(db, lines, destination):
        reserved = _apply_to_all(
            db,
            warehouse.id,
            lines,
            condition=lambda q: Stock.quantity - Stock.reserved_quantity >= q,
            new_values=lambda q: {"reserved_quantity": Stock.reserved_quantity + q},
        )
        if reserved:
            return warehouse, lines

    raise NotEnoughStock()


def _warehouse_or_error(db: Session, code: str) -> Warehouse:
    warehouse = db.query(Warehouse).filter(Warehouse.code == code.upper()).first()
    if warehouse is None:
        raise UnknownWarehouse()
    return warehouse


def release_order(db: Session, warehouse_code: str, items: list[OrderItem], commit=True):
    """Order cancelled: put the reserved items back on the shelf."""
    warehouse = _warehouse_or_error(db, warehouse_code)
    lines = _lines_in_lock_order(items, _load_products(db, items))

    ok = _apply_to_all(
        db, warehouse.id, lines,
        condition=lambda q: Stock.reserved_quantity >= q,
        new_values=lambda q: {"reserved_quantity": Stock.reserved_quantity - q},
        commit=commit,
    )
    if not ok:
        raise NotEnoughStock()
    return warehouse, lines


def fulfil_order(db: Session, warehouse_code: str, items: list[OrderItem], commit=True):
    """Order delivered: the reserved items leave the warehouse for good."""
    warehouse = _warehouse_or_error(db, warehouse_code)
    lines = _lines_in_lock_order(items, _load_products(db, items))

    ok = _apply_to_all(
        db, warehouse.id, lines,
        condition=lambda q: (Stock.reserved_quantity >= q) & (Stock.quantity >= q),
        new_values=lambda q: {
            "quantity": Stock.quantity - q,
            "reserved_quantity": Stock.reserved_quantity - q,
        },
        commit=commit,
    )
    if not ok:
        raise NotEnoughStock()
    return warehouse, lines
