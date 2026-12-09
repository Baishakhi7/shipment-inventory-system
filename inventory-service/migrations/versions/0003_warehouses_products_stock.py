"""warehouses, products and stock

Splits the single "inventory" table into three tables so the system
can have several warehouses:

    inventory (sku, product_name, quantity, reserved_quantity)
        |
        v
    warehouses (code, name, city)
    products   (sku, name)
    stock      (product_id, warehouse_id, quantity, reserved_quantity)

This is a DATA migration as well as a structure change: every existing
inventory row is copied into a warehouse called MAIN, keeping its
quantity and reserved quantity, BEFORE the old table is dropped. So
shipments that already reserved stock still find it.
(The Shipment Service's migration 0003 marks those shipments as MAIN.)

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEFAULT_WAREHOUSE = ("MAIN", "Main Warehouse", "Hyderabad")


def upgrade() -> None:
    # ---------- 1. new tables ----------
    op.create_table(
        'warehouses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('city', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_warehouses_id'), 'warehouses', ['id'], unique=False)
    op.create_index(op.f('ix_warehouses_code'), 'warehouses', ['code'], unique=True)

    op.create_table(
        'products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sku', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_products_id'), 'products', ['id'], unique=False)
    op.create_index(op.f('ix_products_sku'), 'products', ['sku'], unique=True)

    op.create_table(
        'stock',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('warehouse_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('reserved_quantity', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.CheckConstraint('quantity >= 0', name='ck_stock_quantity_non_negative'),
        sa.CheckConstraint('reserved_quantity >= 0', name='ck_stock_reserved_non_negative'),
        sa.CheckConstraint('reserved_quantity <= quantity', name='ck_stock_reserved_within_stock'),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['warehouse_id'], ['warehouses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('product_id', 'warehouse_id', name='uq_stock_product_warehouse'),
    )
    op.create_index(op.f('ix_stock_id'), 'stock', ['id'], unique=False)
    op.create_index(op.f('ix_stock_product_id'), 'stock', ['product_id'], unique=False)
    op.create_index(op.f('ix_stock_warehouse_id'), 'stock', ['warehouse_id'], unique=False)

    # ---------- 2. copy the existing data ----------
    conn = op.get_bind()
    has_rows = conn.execute(sa.text("SELECT COUNT(*) FROM inventory")).scalar()

    if has_rows:
        code, name, city = DEFAULT_WAREHOUSE
        conn.execute(
            sa.text("INSERT INTO warehouses (code, name, city) VALUES (:code, :name, :city)"),
            {"code": code, "name": name, "city": city},
        )
        conn.execute(sa.text(
            "INSERT INTO products (sku, name, created_at) "
            "SELECT sku, product_name, created_at FROM inventory"
        ))
        conn.execute(
            sa.text(
                "INSERT INTO stock (product_id, warehouse_id, quantity, reserved_quantity, created_at, updated_at) "
                "SELECT p.id, w.id, i.quantity, i.reserved_quantity, i.created_at, i.updated_at "
                "FROM inventory i "
                "JOIN products p ON p.sku = i.sku "
                "JOIN warehouses w ON w.code = :code"
            ),
            {"code": code},
        )

    # ---------- 3. remove the old table ----------
    op.drop_index('ix_inventory_sku', table_name='inventory')
    op.drop_index('ix_inventory_id', table_name='inventory')
    op.drop_table('inventory')


def downgrade() -> None:
    # Recreate the single-warehouse table. Stock from several warehouses
    # is ADDED UP per product (the old design can't tell them apart).
    op.create_table(
        'inventory',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_name', sa.String(), nullable=False),
        sa.Column('sku', sa.String(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('reserved_quantity', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.CheckConstraint('quantity >= 0', name='ck_inventory_quantity_non_negative'),
        sa.CheckConstraint('reserved_quantity >= 0', name='ck_inventory_reserved_non_negative'),
        sa.CheckConstraint('reserved_quantity <= quantity', name='ck_inventory_reserved_within_stock'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_inventory_id', 'inventory', ['id'], unique=False)
    op.create_index('ix_inventory_sku', 'inventory', ['sku'], unique=True)

    op.get_bind().execute(sa.text(
        "INSERT INTO inventory (product_name, sku, quantity, reserved_quantity) "
        "SELECT p.name, p.sku, COALESCE(SUM(s.quantity), 0), COALESCE(SUM(s.reserved_quantity), 0) "
        "FROM products p LEFT JOIN stock s ON s.product_id = p.id "
        "GROUP BY p.id"
    ))

    op.drop_table('stock')
    op.drop_table('products')
    op.drop_table('warehouses')
