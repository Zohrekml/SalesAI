"""add product stock and image_url columns

Revision ID: 0004
Revises: 0003
Create Date: 2026-06-18

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("stock", sa.Integer, nullable=False, server_default="0"),
    )
    op.add_column(
        "products",
        sa.Column("image_url", sa.String(512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("products", "image_url")
    op.drop_column("products", "stock")
