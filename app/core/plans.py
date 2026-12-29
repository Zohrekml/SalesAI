from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Plan as PlanRow
from app.db.models import Shop, Subscription

DEFAULT_PLAN = "free"
PLAN_MONTH_DAYS = 30
ALLOWED_DURATIONS_MONTHS = (1, 3, 12)


@dataclass(frozen=True)
class Plan:
    """Limits are enforced per shop. Monthly/daily counts are stored in usage_records; the
    per-minute limit is shared through Redis so every worker applies the same budget.
    `max_*` limits of 0 mean unlimited."""

    name: str
    label: str
    monthly_turns: int
    daily_turns: int
    turns_per_minute: int
    monthly_price_toman: int = 0
    discount_percent_3: int = 0
    discount_percent_12: int = 0
    max_products: int = 0
    max_faqs: int = 0
    max_broadcasts_per_month: int = 0
    description: str = ""


# Fallback table used when the plans table has no row for a key (e.g. unit tests with fake
# shops, or a database that was never seeded).
PLANS: dict[str, Plan] = {
    "free": Plan("free", "رایگان", 500, 50, 8, 0, 0, 0, 100, 20, 0),
    "standard": Plan("standard", "استاندارد", 5000, 500, 20, 990_000, 10, 25, 1000, 100, 5),
    "pro": Plan("pro", "حرفه‌ای", 30000, 2000, 60, 2_990_000, 15, 30, 5000, 300, 20),
}


def plan_for(shop) -> Plan:
    """Legacy/fallback plan lookup from `Shop.plan` without touching the database."""
    return PLANS.get(getattr(shop, "plan", DEFAULT_PLAN) or DEFAULT_PLAN, PLANS[DEFAULT_PLAN])


def plan_from_row(row: PlanRow) -> Plan:
    return Plan(
        name=row.key,
        label=row.name,
        monthly_turns=row.monthly_turns,
        daily_turns=row.daily_turns,
        turns_per_minute=row.turns_per_minute,
        monthly_price_toman=row.monthly_price_toman,
        discount_percent_3=row.discount_percent_3,
        discount_percent_12=row.discount_percent_12,
        max_products=row.max_products,
        max_faqs=row.max_faqs,
        max_broadcasts_per_month=row.max_broadcasts_per_month,
        description=row.description or "",
    )


def plan_from_subscription(sub: Subscription) -> Plan:
    return Plan(
        name=sub.plan_key,
        label=sub.plan_name,
        monthly_turns=sub.monthly_turns,
        daily_turns=sub.daily_turns,
        turns_per_minute=sub.turns_per_minute,
        monthly_price_toman=0,
        max_products=sub.max_products,
        max_faqs=sub.max_faqs,
        max_broadcasts_per_month=sub.max_broadcasts_per_month,
    )


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def plan_price_toman(monthly_price_toman: int, months: int, discount_percent: int) -> int:
    """Total price of `months` at the plan's monthly rate, less the plan's duration discount."""
    full = int(monthly_price_toman) * int(months)
    return round(full * (100 - int(discount_percent)) / 100)


def price_for_plan(plan: Plan, months: int) -> int:
    if months not in ALLOWED_DURATIONS_MONTHS:
        raise ValueError("months must be one of 1, 3, 12")
    discount = {1: 0, 3: plan.discount_percent_3, 12: plan.discount_percent_12}[months]
    return plan_price_toman(plan.monthly_price_toman, months, discount)


def get_active_subscription(
    db: Session, shop_id: int, now: datetime | None = None
) -> Subscription | None:
    now = now or _utcnow()
    return db.scalar(
        select(Subscription)
        .where(
            Subscription.shop_id == shop_id,
            Subscription.status == "active",
            Subscription.starts_at <= now,
            Subscription.ends_at > now,
        )
        .order_by(Subscription.ends_at.desc())
        .limit(1)
    )


def effective_plan(db: Session, shop) -> Plan:
    """The plan in force for a shop right now.

    1. An active subscription's copied limits win.
    2. A shop that has ever had a subscription falls back to the default (free) plan once the
       subscription expires or is cancelled — never to the expired plan.
    3. Shops that never had a subscription use their legacy `plan` column.
    Keys are resolved against the plans table, falling back to the built-in table when no row
    exists. Accepts fake db objects from unit tests."""
    if db is None or not hasattr(db, "scalar"):
        return plan_for(shop)
    sub = get_active_subscription(db, shop.id)
    if sub is not None:
        return plan_from_subscription(sub)
    had_subscription = db.scalar(
        select(Subscription.id).where(Subscription.shop_id == shop.id).limit(1)
    )
    if had_subscription is not None:
        key = DEFAULT_PLAN
    else:
        key = getattr(shop, "plan", None) or DEFAULT_PLAN
    row = db.scalar(select(PlanRow).where(PlanRow.key == key))
    if row is not None:
        return plan_from_row(row)
    return PLANS.get(key, PLANS[DEFAULT_PLAN])


def subscription_window(months: int, now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or _utcnow()
    return now, now + timedelta(days=PLAN_MONTH_DAYS * int(months))


# Rows seeded by migration 0012 (and re-seeded by integration tests after they truncate tables).
DEFAULT_PLAN_ROWS: list[dict] = [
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


def seed_default_plans(session) -> None:
    """Inserts any missing default plan rows (idempotent)."""
    existing = {row.key for row in session.scalars(select(PlanRow)).all()}
    added = False
    for data in DEFAULT_PLAN_ROWS:
        if data["key"] not in existing:
            session.add(PlanRow(**data))
            added = True
    if added:
        session.commit()
