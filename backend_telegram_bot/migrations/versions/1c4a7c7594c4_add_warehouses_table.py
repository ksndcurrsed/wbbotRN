"""add warehouses table

Revision ID: 1c4a7c7594c4
Revises: ae04ae53b304
Create Date: 2025-07-24 12:05:24.258276

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1c4a7c7594c4'
down_revision: Union[str, Sequence[str], None] = 'ae04ae53b304'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'warehouses',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('name', sa.String(), unique=True, nullable=False)
    )


def downgrade() -> None:
    op.drop_table('warehouses')
