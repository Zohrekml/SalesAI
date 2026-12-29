"""add plans, subscriptions, leads and platform admins

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-29

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEFAULT_PLANS = [
    {
        "key": "free",
        "name": "رایگان",
        "description": "برای شروع و تست دستیار؛ مناسب فروشگاه‌های کوچک",
        "monthly_price_toman": 0,
        "discount_percent_3": 0,
        "discount_percent_12": 0,
        "monthly_turns": 500,
        "daily_turns": 50,
        "turns_per_minute": 8,
        "max_products": 100,
        "max_faqs": 20,
        "max_broadcasts_per_month": 0,
        "is_active": True,
        "sort_order": 1,
    },
    {
        "key": "standard",
        "name": "استاندارد",
        "description": "مناسب فروشگاه‌های در حال رشد با ترافیک متوسط",
        "monthly_price_toman": 990_000,
        "discount_percent_3": 10,
        "discount_percent_12": 25,
        "monthly_turns": 5_000,
        "daily_turns": 500,
        "turns_per_minute": 20,
        "max_products": 1_000,
        "max_faqs": 100,
        "max_broadcasts_per_month": 5,
        "is_active": True,
        "sort_order": 2,
    },
    {
        "key": "pro",
        "name": "حرفه‌ای",
        "description": "برای فروشگاه‌های پرترافیک با نیاز به ظرفیت و امکانات بیشتر",
        "monthly_price_toman": 2_990_000,
        "discount_percent_3": 15,
        "discount_percent_12": 30,
        "monthly_turns": 30_000,
        "daily_turns": 2_000,
        "turns_per_minute": 60,
        "max_products": 5_000,
        "max_faqs": 300,
        "max_broadcasts_per_month": 20,
        "is_active": True,
        "sort_order": 3,
    },
]


def upgrade() -> None:
    op.create_table(
        "platform_admins",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_platform_admins_username", "platform_admins", ["username"], unique=True)

    op.create_table(
        "plans",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("monthly_price_toman", sa.Integer, nullable=False, server_default="0"),
        sa.Column("discount_percent_3", sa.Integer, nullable=False, server_default="0"),
        sa.Column("discount_percent_12", sa.Integer, nullable=False, server_default="0"),
        sa.Column("monthly_turns", sa.Integer, nullable=False, server_default="0"),
        sa.Column("daily_turns", sa.Integer, nullable=False, server_default="0"),
        sa.Column("turns_per_minute", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_products", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_faqs", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_broadcasts_per_month", sa.Integer, nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_plans_key", "plans", ["key"], unique=True)

    plans_table = sa.table(
        "plans",
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("monthly_price_toman", sa.Integer),
        sa.column("discount_percent_3", sa.Integer),
        sa.column("discount_percent_12", sa.Integer),
        sa.column("monthly_turns", sa.Integer),
        sa.column("daily_turns", sa.Integer),
        sa.column("turns_per_minute", sa.Integer),
        sa.column("max_products", sa.Integer),
        sa.column("max_faqs", sa.Integer),
        sa.column("max_broadcasts_per_month", sa.Integer),
        sa.column("is_active", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(plans_table, DEFAULT_PLANS)

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("shop_id", sa.Integer, sa.ForeignKey("shops.id"), nullable=False, index=True),
        sa.Column("plan_key", sa.String(32), nullable=False),
        sa.Column("plan_name", sa.String(128), nullable=False),
        sa.Column("months", sa.Integer, nullable=False, server_default="1"),
        sa.Column("starts_at", sa.DateTime, nullable=False),
        sa.Column("ends_at", sa.DateTime, nullable=False),
        sa.Column("monthly_turns", sa.Integer, nullable=False),
        sa.Column("daily_turns", sa.Integer, nullable=False),
        sa.Column("turns_per_minute", sa.Integer, nullable=False),
        sa.Column("max_products", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_faqs", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_broadcasts_per_month", sa.Integer, nullable=False, server_default="0"),
        sa.Column("price_toman", sa.Integer, nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("note", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "activated_by_admin_id",
            sa.Integer,
            sa.ForeignKey("platform_admins.id"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_subscriptions_shop_status", "subscriptions", ["shop_id", "status", "ends_at"])

    op.create_table(
        "leads",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("mobile", sa.String(32), nullable=False),
        sa.Column("shop_name", sa.String(255), nullable=False),
        sa.Column("shop_url", sa.String(512), nullable=True),
        sa.Column("plan_key", sa.String(32), nullable=False),
        sa.Column("months", sa.Integer, nullable=False, server_default="1"),
        sa.Column("quoted_price_toman", sa.Integer, nullable=False, server_default="0"),
        sa.Column("message", sa.Text, nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="new"),
        sa.Column("admin_note", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_leads_status_created", "leads", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_leads_status_created", table_name="leads")
    op.drop_table("leads")
    op.drop_index("ix_subscriptions_shop_status", table_name="subscriptions")
    op.drop_table("subscriptions")
    op.drop_index("ix_plans_key", table_name="plans")
    op.drop_table("plans")
    op.drop_index("ix_platform_admins_username", table_name="platform_admins")
    op.drop_table("platform_admins")
