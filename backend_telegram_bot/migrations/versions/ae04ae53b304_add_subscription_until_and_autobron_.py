"""add subscription_until and autobron_count to users

Revision ID: ae04ae53b304
Revises: 73befd56e7b8
Create Date: 2025-07-24 11:52:58.194205

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ae04ae53b304'
down_revision: Union[str, Sequence[str], None] = '73befd56e7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('subscription_until', sa.DateTime(), nullable=True))
    op.add_column('users', sa.Column('autobron_count', sa.Integer(), nullable=True, server_default='0'))


def downgrade() -> None:
    op.drop_column('users', 'subscription_until')
    op.drop_column('users', 'autobron_count')
