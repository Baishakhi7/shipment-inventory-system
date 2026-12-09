"""
Stock management: warehouses, products and stock rows.

(Reserving stock for orders lives in allocation_service.py.)
"""
from sqlalchemy import func, update
from sqlalchemy.orm import Session, joinedload

from app.cache import invalidate_catalogue
from app.models.inventory import Product, Stock, Warehouse
from app.schemas.inventory import StockCreate, WarehouseCreate, WarehouseUpdate


# ============================================================
# ATOMIC UPDATE HELPER  (see allocation_service.py for the "why")
# ============================================================
# One UPDATE ... WHERE ... statement = check + change in one step,
# so two requests at the same moment can't both pass the check.

def _atomic_update(db: Session, *conditions, **new_values) -> bool:
    result = db.execute(
        update(Stock)
        .where(*conditions)
        .values(**new_values)
    )
    db.commit()
    invalidate_catalogue()
    return result.rowcount == 1


# ============================================================
# WAREHOUSES
# ============================================================

def list_warehouses(db: Session):
    return db.query(Warehouse).order_by(Warehouse.code).all()


def get_warehouse_by_code(db: Session, code: str):
    return db.query(Warehouse).filter(Warehouse.code == code.upper()).first()


def get_warehouse(db: Session, warehouse_id: int):
    return db.get(Warehouse, warehouse_id)


def create_warehouse(db: Session, data: WarehouseCreate) -> Warehouse:
    warehouse = Warehouse(code=data.code, name=data.name.strip(), city=data.city.strip())
    db.add(warehouse)
    db.commit()
    db.refresh(warehouse)
    return warehouse


def update_warehouse(db: Session, warehouse: Warehouse, data: WarehouseUpdate) -> Warehouse:
    warehouse.name = data.name.strip()
    warehouse.city = data.city.strip()
    db.commit()
    db.refresh(warehouse)
    return warehouse


# ============================================================
# PRODUCT CATALOGUE
# ============================================================

def product_catalogue(db: Session):
    """
    Every product with its total FREE stock across all warehouses.
    One SQL query with SUM + GROUP BY (instead of looping in Python).

    SELECT p.sku, p.name, COALESCE(SUM(s.quantity - s.reserved_quantity), 0)
    FROM products p LEFT JOIN stock s ON s.product_id = p.id
    GROUP BY p.id ORDER BY p.name
    """
    available = func.coalesce(
        func.sum(Stock.quantity - Stock.reserved_quantity), 0
    )
    rows = (
        db.query(Product.sku, Product.name, available.label("available"))
        .outerjoin(Stock, Stock.product_id == Product.id)
        .group_by(Product.id)
        .order_by(Product.name)
        .all()
    )
    return [{"sku": r.sku, "name": r.name, "available": int(r.available)} for r in rows]


# ============================================================
# STOCK ROWS
# ============================================================

def stock_to_dict(stock: Stock) -> dict:
    return {
        "id": stock.id,
        "sku": stock.product.sku,
        "product_name": stock.product.name,
        "warehouse_code": stock.warehouse.code,
        "warehouse_city": stock.warehouse.city,
        "quantity": stock.quantity,
        "reserved_quantity": stock.reserved_quantity,
        "available": stock.available,
        "updated_at": stock.updated_at,
    }


def list_stock(db: Session, warehouse_code: str | None = None):
    # joinedload = fetch product + warehouse in the SAME query
    # (avoids the "N+1 queries" problem: 1 query for the list,
    #  then 1 extra query per row)
    query = (
        db.query(Stock)
        .options(joinedload(Stock.product), joinedload(Stock.warehouse))
        .join(Stock.warehouse)
        .join(Stock.product)
    )
    if warehouse_code:
        query = query.filter(Warehouse.code == warehouse_code.upper())

    rows = query.order_by(Product.name, Warehouse.code).all()
    return [stock_to_dict(s) for s in rows]


def low_stock(db: Session, threshold: int):
    """Stock lines whose FREE quantity is at or below the threshold - time to restock."""
    rows = (
        db.query(Stock)
        .options(joinedload(Stock.product), joinedload(Stock.warehouse))
        .filter(Stock.quantity - Stock.reserved_quantity <= threshold)
        .order_by(Stock.quantity - Stock.reserved_quantity)
        .all()
    )
    return [stock_to_dict(s) for s in rows]


def get_stock(db: Session, stock_id: int):
    return db.get(Stock, stock_id)


def find_stock(db: Session, product_id: int, warehouse_id: int):
    return (
        db.query(Stock)
        .filter(Stock.product_id == product_id, Stock.warehouse_id == warehouse_id)
        .first()
    )


def get_or_create_product(db: Session, sku: str, name: str) -> Product:
    product = db.query(Product).filter(Product.sku == sku).first()
    if product is None:
        product = Product(sku=sku, name=name.strip())
        db.add(product)
        db.flush()   # gives it an id without committing yet
    return product


def create_stock(db: Session, data: StockCreate, warehouse: Warehouse):
    """Returns the new Stock, or None if this product is already in that warehouse."""
    product = get_or_create_product(db, data.sku.strip(), data.product_name)

    if find_stock(db, product.id, warehouse.id) is not None:
        db.rollback()
        return None

    stock = Stock(product=product, warehouse=warehouse, quantity=data.quantity)
    db.add(stock)
    db.commit()
    invalidate_catalogue()
    db.refresh(stock)
    return stock


def add_stock(db: Session, stock: Stock, quantity: int) -> Stock:
    # quantity = quantity + N, done by the database:
    # two restocks at once can't overwrite each other ("lost update")
    _atomic_update(db, Stock.id == stock.id, quantity=Stock.quantity + quantity)
    db.refresh(stock)
    return stock


def set_quantity(db: Session, stock: Stock, quantity: int):
    """New total must never drop below what's reserved. None if it would."""
    ok = _atomic_update(
        db,
        Stock.id == stock.id,
        Stock.reserved_quantity <= quantity,
        quantity=quantity,
    )
    if not ok:
        return None
    db.refresh(stock)
    return stock


def delete_stock(db: Session, stock: Stock):
    db.delete(stock)
    db.commit()
    invalidate_catalogue()
