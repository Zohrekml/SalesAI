"""add channel identities and per-shop channel config

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-08

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    channel_type = postgresql.ENUM("telegram", "web", name="channeltype", create_type=False)
    op.execute("CREATE TYPE channeltype AS ENUM ('telegram', 'web')")

    op.create_table(
        "end_users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "channel_identities",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("end_user_id", sa.Integer, sa.ForeignKey("end_users.id"), nullable=False, index=True),
        sa.Column("shop_id", sa.Integer, sa.ForeignKey("shops.id"), nullable=False, index=True),
        sa.Column("channel", channel_type, nullable=False),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "shop_id", "channel", "external_id", name="uq_channel_identities_shop_channel_external"
        ),
    )
    op.create_index(
        "ix_channel_identities_channel_external", "channel_identities", ["channel", "external_id"]
    )

    op.create_table(
        "shop_channels",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("shop_id", sa.Integer, sa.ForeignKey("shops.id"), nullable=False, index=True),
        sa.Column("channel", channel_type, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("allowed_origins", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("config", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("shop_id", "channel", name="uq_shop_channels_shop_channel"),
    )

    op.add_column(
        "conversations", sa.Column("channel_identity_id", sa.Integer, nullable=True)
    )
    op.create_foreign_key(
        "fk_conversations_channel_identity_id",
        "conversations",
        "channel_identities",
        ["channel_identity_id"],
        ["id"],
    )
    op.create_index("ix_conversations_channel_identity_id", "conversations", ["channel_identity_id"])
    op.alter_column("conversations", "telegram_user_id", existing_type=sa.BigInteger(), nullable=True)

    # Backfill: every existing Telegram conversation gets an EndUser + ChannelIdentity so the
    # channel-agnostic code path can read old rows without a special case.
    op.execute(
        """
        DO $$
        DECLARE
            r RECORD;
            new_user_id INTEGER;
            new_identity_id INTEGER;
        BEGIN
            FOR r IN
                SELECT DISTINCT shop_id, telegram_user_id
                FROM conversations
                WHERE telegram_user_id IS NOT NULL
            LOOP
                INSERT INTO end_users (display_name) VALUES (NULL) RETURNING id INTO new_user_id;
                INSERT INTO channel_identities (end_user_id, shop_id, channel, external_id)
                VALUES (new_user_id, r.shop_id, 'telegram', r.telegram_user_id::text)
                RETURNING id INTO new_identity_id;

                UPDATE conversations
                SET channel_identity_id = new_identity_id
                WHERE shop_id = r.shop_id AND telegram_user_id = r.telegram_user_id;
            END LOOP;
        END $$
        """
    )


def downgrade() -> None:
    op.drop_index("ix_conversations_channel_identity_id", table_name="conversations")
    op.drop_constraint(
        "fk_conversations_channel_identity_id", "conversations", type_="foreignkey"
    )
    op.drop_column("conversations", "channel_identity_id")
    # Web conversations have no Telegram id; the old schema requires one.
    op.execute("UPDATE conversations SET telegram_user_id = 0 WHERE telegram_user_id IS NULL")
    op.alter_column("conversations", "telegram_user_id", existing_type=sa.BigInteger(), nullable=False)

    op.drop_table("shop_channels")
    op.drop_index("ix_channel_identities_channel_external", table_name="channel_identities")
    op.drop_table("channel_identities")
    op.drop_table("end_users")
    op.execute("DROP TYPE IF EXISTS channeltype")
