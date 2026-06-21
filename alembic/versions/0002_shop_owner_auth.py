"""add shop owner auth columns

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("shops", sa.Column("owner_email", sa.String(255), nullable=True))
    op.add_column("shops", sa.Column("hashed_password", sa.String(255), nullable=True))
    op.create_unique_constraint("uq_shops_owner_email", "shops", ["owner_email"])


def downgrade() -> None:
    op.drop_constraint("uq_shops_owner_email", "shops", type_="unique")
    op.drop_column("shops", "hashed_password")
    op.drop_column("shops", "owner_email")
