"""add stock safety checks

Second migration - an example of changing a table that already
has data in it. No data is deleted; PostgreSQL just starts
enforcing three rules on the inventory table:

  quantity >= 0
  reserved_quantity >= 0
  reserved_quantity <= quantity

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_inventory_quantity_non_negative", "inventory", "quantity >= 0"
    )
    op.create_check_constraint(
        "ck_inventory_reserved_non_negative", "inventory", "reserved_quantity >= 0"
    )
    op.create_check_constraint(
        "ck_inventory_reserved_within_stock", "inventory", "reserved_quantity <= quantity"
    )


def downgrade() -> None:
    op.drop_constraint("ck_inventory_reserved_within_stock", "inventory", type_="check")
    op.drop_constraint("ck_inventory_reserved_non_negative", "inventory", type_="check")
    op.drop_constraint("ck_inventory_quantity_non_negative", "inventory", type_="check")
