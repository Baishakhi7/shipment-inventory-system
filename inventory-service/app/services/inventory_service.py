from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.schemas.inventory import (
    InventoryCreate,
    InventoryUpdate,
    QuantityUpdate
)


# CREATE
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


# GET ALL
def get_all_inventory(db: Session):
    return db.query(Inventory).all()


# GET BY ID
def get_inventory_by_id(
    db: Session,
    inventory_id: int
):
    return db.query(Inventory).filter(
        Inventory.id == inventory_id
    ).first()


# GET BY SKU
def get_inventory_by_sku(
    db: Session,
    sku: str
):
    return db.query(Inventory).filter(
        Inventory.sku == sku
    ).first()


# UPDATE PRODUCT DETAILS
def update_inventory(
    db: Session,
    inventory: Inventory,
    inventory_data: InventoryUpdate
):
    inventory.product_name = inventory_data.product_name
    inventory.quantity = inventory_data.quantity

    db.commit()
    db.refresh(inventory)

    return inventory


# ADD STOCK
def add_stock(
    db: Session,
    inventory: Inventory,
    quantity_data: QuantityUpdate
):
    inventory.quantity += quantity_data.quantity

    db.commit()
    db.refresh(inventory)

    return inventory


# RESERVE STOCK
def reserve_stock(
    db: Session,
    inventory: Inventory,
    quantity_data: QuantityUpdate
):
    available_stock = (
        inventory.quantity
        - inventory.reserved_quantity
    )

    if available_stock < quantity_data.quantity:
        return None

    inventory.reserved_quantity += quantity_data.quantity

    db.commit()
    db.refresh(inventory)

    return inventory


# RELEASE RESERVED STOCK
def release_stock(
    db: Session,
    inventory: Inventory,
    quantity_data: QuantityUpdate
):
    if inventory.reserved_quantity < quantity_data.quantity:
        return None

    inventory.reserved_quantity -= quantity_data.quantity

    db.commit()
    db.refresh(inventory)

    return inventory


# DELETE
def delete_inventory(
    db: Session,
    inventory: Inventory
):
    db.delete(inventory)
    db.commit()