"""add toman cost metering and active conversation tracking

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-29

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "usage_records",
        sa.Column("embedding_tokens", sa.Integer, nullable=False, server_default="0"),
    )
    op.add_column(
        "usage_records",
        sa.Column("cost_toman", sa.Numeric(12, 2), nullable=False, server_default="0"),
    )
    op.add_column(
        "channel_identities", sa.Column("active_conversation_id", sa.Integer, nullable=True)
    )
    op.create_foreign_key(
        "fk_channel_identities_active_conversation_id",
        "channel_identities",
        "conversations",
        ["active_conversation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_channel_identities_active_conversation_id",
        "channel_identities",
        ["active_conversation_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_channel_identities_active_conversation_id", table_name="channel_identities")
    op.drop_constraint(
        "fk_channel_identities_active_conversation_id", "channel_identities", type_="foreignkey"
    )
    op.drop_column("channel_identities", "active_conversation_id")
    op.drop_column("usage_records", "cost_toman")
    op.drop_column("usage_records", "embedding_tokens")
