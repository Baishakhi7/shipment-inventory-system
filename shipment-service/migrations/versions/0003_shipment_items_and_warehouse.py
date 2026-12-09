"""shipment items and warehouse

A shipment can now contain several products, so sku + quantity move
out of "shipments" into a new "shipment_items" table (one row per
product). Shipments also remember which warehouse ships them.

DATA MIGRATION - existing shipments keep their contents:
  1. create shipment_items, add shipments.warehouse_code
  2. copy every shipment's (sku, quantity) into shipment_items
  3. mark existing shipments as shipped from warehouse MAIN
     (the Inventory Service's migration 0003 moved all old stock there)
  4. only THEN drop the old sku / quantity columns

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


def upgrade() -> None:
    # 1. new table + new column
    op.create_table(
        'shipment_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('shipment_id', sa.Integer(), nullable=False),
        sa.Column('sku', sa.String(), nullable=False),
        sa.Column('product_name', sa.String(), nullable=True),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.CheckConstraint('quantity > 0', name='ck_shipment_items_quantity_positive'),
        sa.ForeignKeyConstraint(['shipment_id'], ['shipments.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_shipment_items_id'), 'shipment_items', ['id'], unique=False)
    op.create_index(op.f('ix_shipment_items_shipment_id'), 'shipment_items', ['shipment_id'], unique=False)
    op.create_index(op.f('ix_shipment_items_sku'), 'shipment_items', ['sku'], unique=False)

    op.add_column('shipments', sa.Column('warehouse_code', sa.String(), nullable=True))
    op.create_index(op.f('ix_shipments_warehouse_code'), 'shipments', ['warehouse_code'], unique=False)

    # 2 + 3. copy the data
    conn = op.get_bind()
    conn.execute(sa.text(
        "INSERT INTO shipment_items (shipment_id, sku, quantity) "
        "SELECT id, sku, quantity FROM shipments"
    ))
    conn.execute(sa.text("UPDATE shipments SET warehouse_code = 'MAIN'"))

    # 4. drop the old columns
    op.drop_index('ix_shipments_sku', table_name='shipments')
    op.drop_column('shipments', 'quantity')
    op.drop_column('shipments', 'sku')


def downgrade() -> None:
    # Bring back sku/quantity, filled from each shipment's FIRST item
    # (the old design could only hold one product per shipment).
    op.add_column('shipments', sa.Column('sku', sa.String(), nullable=True))
    op.add_column('shipments', sa.Column('quantity', sa.Integer(), nullable=True))

    conn = op.get_bind()
    conn.execute(sa.text(
        "UPDATE shipments s SET sku = i.sku, quantity = i.quantity "
        "FROM (SELECT DISTINCT ON (shipment_id) shipment_id, sku, quantity "
        "      FROM shipment_items ORDER BY shipment_id, id) i "
        "WHERE i.shipment_id = s.id"
    ))
    conn.execute(sa.text("UPDATE shipments SET sku = 'UNKNOWN', quantity = 1 WHERE sku IS NULL"))

    op.alter_column('shipments', 'sku', nullable=False)
    op.alter_column('shipments', 'quantity', nullable=False)
    op.create_index('ix_shipments_sku', 'shipments', ['sku'], unique=False)

    op.drop_index(op.f('ix_shipments_warehouse_code'), table_name='shipments')
    op.drop_column('shipments', 'warehouse_code')
    op.drop_table('shipment_items')
