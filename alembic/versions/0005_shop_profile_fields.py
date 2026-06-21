"""add shop profile, personality, welcome and instructions fields

Revision ID: 0005
Revises: 0004
Create Date: 2026-06-19

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("shops", sa.Column("logo_url", sa.String(512), nullable=True))
    op.add_column(
        "shops", sa.Column("description", sa.Text, nullable=False, server_default="")
    )
    op.add_column(
        "shops",
        sa.Column("categories", sa.JSON, nullable=False, server_default="[]"),
    )
    op.add_column(
        "shops", sa.Column("support_info", sa.Text, nullable=False, server_default="")
    )
    op.add_column(
        "shops", sa.Column("welcome_message", sa.Text, nullable=False, server_default="")
    )
    op.add_column(
        "shops",
        sa.Column(
            "smart_engagement_enabled", sa.Boolean, nullable=False, server_default=sa.true()
        ),
    )
    op.add_column(
        "shops",
        sa.Column(
            "starter_messages",
            sa.JSON,
            nullable=False,
            server_default='["How can I help you?"]',
        ),
    )
    op.add_column(
        "shops", sa.Column("specialties", sa.JSON, nullable=False, server_default="[]")
    )
    op.add_column(
        "shops",
        sa.Column("communication_rules", sa.Text, nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("shops", "communication_rules")
    op.drop_column("shops", "specialties")
    op.drop_column("shops", "starter_messages")
    op.drop_column("shops", "smart_engagement_enabled")
    op.drop_column("shops", "welcome_message")
    op.drop_column("shops", "support_info")
    op.drop_column("shops", "categories")
    op.drop_column("shops", "description")
    op.drop_column("shops", "logo_url")
