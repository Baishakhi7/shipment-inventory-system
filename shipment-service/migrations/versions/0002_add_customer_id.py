"""add customer id

Links each shipment to the customer's user account, so customers only
see their own shipments. The column allows NULL, so shipments that
already exist are kept as they are (no customer linked).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09 15:31:14.194747

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('shipments', sa.Column('customer_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_shipments_customer_id'), 'shipments', ['customer_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_shipments_customer_id'), table_name='shipments')
    op.drop_column('shipments', 'customer_id')
