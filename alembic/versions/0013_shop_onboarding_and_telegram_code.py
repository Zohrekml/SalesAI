"""add shop onboarding flag and telegram deep-link code

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-30

"""
import secrets
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("shops", sa.Column("telegram_code", sa.String(16), nullable=True))
    op.add_column("shops", sa.Column("onboarding_completed_at", sa.DateTime(), nullable=True))
    op.create_index("ix_shops_telegram_code", "shops", ["telegram_code"], unique=True)

    # Existing shops were created before the onboarding wizard existed: mark them as already
    # onboarded and give each a deep-link code so their Telegram links keep working.
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id FROM shops")).fetchall()
    used: set[str] = set()
    for (shop_id,) in rows:
        code = secrets.token_hex(5)
        while code in used:
            code = secrets.token_hex(5)
        used.add(code)
        conn.execute(
            sa.text(
                "UPDATE shops SET telegram_code = :code, onboarding_completed_at = CURRENT_TIMESTAMP "
                "WHERE id = :id"
            ),
            {"code": code, "id": shop_id},
        )


def downgrade() -> None:
    op.drop_index("ix_shops_telegram_code", table_name="shops")
    op.drop_column("shops", "onboarding_completed_at")
    op.drop_column("shops", "telegram_code")
