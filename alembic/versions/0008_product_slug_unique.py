"""make product slugs unique per shop

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-08

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Deep links resolve a product by (shop_id, slug) and expect one row.
    # Existing duplicates are renamed before the constraint is added. The new slug is derived
    # from the row id (guaranteed unique within the table) and truncated to fit VARCHAR(64),
    # and we keep bumping a counter until it no longer collides with any existing slug in the
    # same shop — a plain `slug || '-' || rn` can collide with an existing "x-2" or overflow
    # the column and abort the migration.
    op.execute(
        """
        DO $$
        DECLARE
            rec RECORD;
            attempt INTEGER;
            suffix TEXT;
            candidate TEXT;
        BEGIN
            CREATE TEMP TABLE _duplicate_product_slugs ON COMMIT DROP AS
                SELECT id, shop_id, slug,
                       row_number() OVER (PARTITION BY shop_id, slug ORDER BY id) AS rn
                FROM products;

            FOR rec IN
                SELECT id, shop_id, slug
                FROM _duplicate_product_slugs
                WHERE rn > 1
                ORDER BY id
            LOOP
                attempt := 0;
                LOOP
                    attempt := attempt + 1;
                    suffix := CASE WHEN attempt = 1
                        THEN '-' || rec.id::text
                        ELSE '-' || rec.id::text || '-' || attempt::text
                    END;
                    candidate := left(rec.slug, 64 - length(suffix)) || suffix;
                    EXIT WHEN NOT EXISTS (
                        SELECT 1 FROM products p
                        WHERE p.shop_id = rec.shop_id
                          AND p.slug = candidate
                          AND p.id <> rec.id
                    );
                END LOOP;

                UPDATE products SET slug = candidate WHERE id = rec.id;
            END LOOP;
        END $$;
        """
    )
    op.create_unique_constraint("uq_products_shop_slug", "products", ["shop_id", "slug"])


def downgrade() -> None:
    op.drop_constraint("uq_products_shop_slug", "products", type_="unique")
