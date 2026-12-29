"""add usage records and shop plans

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-15

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "shops",
        sa.Column("plan", sa.String(32), nullable=False, server_default="free"),
    )

    channel_type = postgresql.ENUM("telegram", "web", name="channeltype", create_type=False)
    op.create_table(
        "usage_records",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("shop_id", sa.Integer, sa.ForeignKey("shops.id"), nullable=False),
        sa.Column(
            "conversation_id", sa.Integer, sa.ForeignKey("conversations.id"), nullable=True
        ),
        sa.Column("channel", channel_type, nullable=True),
        sa.Column("kind", sa.String(32), nullable=False, server_default="turn"),
        sa.Column("model", sa.String(64), nullable=True),
        sa.Column("prompt_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_usage_records_shop_id", "usage_records", ["shop_id"])
    op.create_index(
        "ix_usage_records_shop_created", "usage_records", ["shop_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_usage_records_shop_created", table_name="usage_records")
    op.drop_index("ix_usage_records_shop_id", table_name="usage_records")
    op.drop_table("usage_records")
    op.drop_column("shops", "plan")
