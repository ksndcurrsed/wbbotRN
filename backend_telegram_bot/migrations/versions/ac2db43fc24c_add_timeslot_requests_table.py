"""add timeslot_requests table

Revision ID: ac2db43fc24c
Revises: 1c4a7c7594c4
Create Date: 2025-07-24 13:06:58.436033

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ac2db43fc24c'
down_revision: Union[str, Sequence[str], None] = '1c4a7c7594c4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'timeslot_requests',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('telegram_id', sa.BigInteger(), nullable=False),
        sa.Column('warehouse_id', sa.Integer(), nullable=True),
        sa.Column('warehouse_name', sa.String(), nullable=True),
        sa.Column('supply_type', sa.String(), nullable=True),
        sa.Column('date_choice', sa.String(), nullable=True),
        sa.Column('coefficient', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=False, server_default='pending'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('result_info', sa.String(), nullable=True)
    )


def downgrade() -> None:
    op.drop_table('timeslot_requests')
