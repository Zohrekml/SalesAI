"""add bale to channeltype enum

Revision ID: 0014
Revises: 0013
Create Date: 2027-01-01

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PostgreSQL enum values cannot be removed individually, so downgrade leaves the extra value
    # in place (it is unused until the next upgrade; dropping migration 0009 drops the whole
    # channeltype type and re-creating it starts from telegram/web again).
    op.execute("ALTER TYPE channeltype ADD VALUE IF NOT EXISTS 'bale'")


def downgrade() -> None:
    pass
