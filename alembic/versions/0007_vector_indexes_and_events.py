"""add hnsw vector indexes and new event types

Revision ID: 0007
Revises: 0006
Create Date: 2026-06-22

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_products_embedding_hnsw "
        "ON products USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_faqs_embedding_hnsw "
        "ON faqs USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute("ALTER TYPE eventtype ADD VALUE IF NOT EXISTS 'product_click'")
    op.execute("ALTER TYPE eventtype ADD VALUE IF NOT EXISTS 'conversation_end'")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_faqs_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_products_embedding_hnsw")
    # Postgres cannot drop enum values; downgrading the enum requires
    # recreating the type, which is intentionally not done here.
