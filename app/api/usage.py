from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop
from app.core.plans import effective_plan, get_active_subscription
from app.core.quota import TURN_KIND, Admission
from app.db.base import get_session
from app.db.models import Shop, UsageRecord

router = APIRouter(prefix="/api", tags=["usage"])

DAILY_SERIES_DAYS = 14


class UsageTotals(BaseModel):
    turns: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_toman: float


class UsageLimits(BaseModel):
    monthly_turns: int
    daily_turns: int
    turns_per_minute: int


class DailyUsage(BaseModel):
    date: str
    turns: int


class UsageOut(BaseModel):
    plan: str
    plan_label: str
    period_start: str
    period_end: str
    month: UsageTotals
    today_turns: int
    remaining_turns: int
    limits: UsageLimits
    by_channel: dict[str, int]
    daily: list[DailyUsage]
    subscription_ends_at: str | None = None


@router.get("/usage", response_model=UsageOut)
def get_usage(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    plan = effective_plan(db, shop)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    subscription = get_active_subscription(db, shop.id, now)
    month_start = datetime(now.year, now.month, 1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)

    month = Admission.month_usage(db, shop.id, now)
    today_turns = Admission.daily_turns(db, shop.id, now)

    channel_rows = db.execute(
        select(UsageRecord.channel, func.count())
        .where(
            UsageRecord.shop_id == shop.id,
            UsageRecord.kind == TURN_KIND,
            UsageRecord.created_at >= month_start,
        )
        .group_by(UsageRecord.channel)
    ).all()
    by_channel = {
        (channel.value if hasattr(channel, "value") else "unknown"): int(count)
        for channel, count in channel_rows
    }

    since = (now - timedelta(days=DAILY_SERIES_DAYS - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    daily_rows = db.execute(
        select(func.date(UsageRecord.created_at), func.count())
        .where(
            UsageRecord.shop_id == shop.id,
            UsageRecord.kind == TURN_KIND,
            UsageRecord.created_at >= since,
        )
        .group_by(func.date(UsageRecord.created_at))
    ).all()
    counts_by_day = {day: int(count) for day, count in daily_rows}
    daily = [
        DailyUsage(
            date=(since.date() + timedelta(days=offset)).isoformat(),
            turns=counts_by_day.get(since.date() + timedelta(days=offset), 0),
        )
        for offset in range(DAILY_SERIES_DAYS)
    ]

    return UsageOut(
        plan=plan.name,
        plan_label=plan.label,
        period_start=month_start.date().isoformat(),
        period_end=(next_month - timedelta(days=1)).date().isoformat(),
        month=UsageTotals(
            turns=month.turns,
            prompt_tokens=month.prompt_tokens,
            completion_tokens=month.completion_tokens,
            total_tokens=month.total_tokens,
            cost_toman=round(month.cost_toman, 2),
        ),
        today_turns=today_turns,
        remaining_turns=max(plan.monthly_turns - month.turns, 0),
        limits=UsageLimits(
            monthly_turns=plan.monthly_turns,
            daily_turns=plan.daily_turns,
            turns_per_minute=plan.turns_per_minute,
        ),
        by_channel=by_channel,
        daily=daily,
        subscription_ends_at=(subscription.ends_at.isoformat() if subscription else None),
    )
