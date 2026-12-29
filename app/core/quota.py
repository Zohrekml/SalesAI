import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.core.plans import Plan, effective_plan
from app.core.redis_client import get_redis_client
from app.db.models import ChannelIdentity, UsageRecord

logger = logging.getLogger(__name__)

RATE_WINDOW_SECONDS = 60
# Arbitrary but fixed namespace for pg_advisory_xact_lock(namespace, shop_id) so quota
# reservations for one shop never collide with unrelated locks.
QUOTA_LOCK_NAMESPACE = 7101
TURN_KIND = "turn"


class QuotaExceeded(Exception):
    def __init__(self, detail: str, retry_after: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.retry_after = retry_after


@dataclass(frozen=True)
class MonthUsage:
    turns: int
    prompt_tokens: int
    completion_tokens: int
    cost_toman: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def _utcnow() -> datetime:
    # Column timestamps are naive UTC (the engine pins the session timezone to UTC).
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _month_start(now: datetime) -> datetime:
    return datetime(now.year, now.month, 1)


def _day_start(now: datetime) -> datetime:
    return datetime(now.year, now.month, now.day)


class Admission:
    """Gate every billable customer turn on the shop's plan before any LLM call is made.

    Per-minute limits are per shop and live in Redis (shared across workers and channels);
    daily/monthly counts come from `usage_records` rows of kind "turn", which is the billing
    source of truth. Welcome messages are still recorded for token accounting but do not
    consume the message quota. Redis errors fail open so a cache outage cannot take chat down.
    """

    @classmethod
    def check(
        cls,
        db: Session,
        shop,
        identity: ChannelIdentity | None = None,
        *,
        enforce_rate: bool = True,
    ) -> None:
        plan = effective_plan(db, shop)
        if enforce_rate:
            cls._enforce_rate(shop, plan)

        now = _utcnow()
        daily = cls.daily_turns(db, shop.id, now)
        if daily >= plan.daily_turns:
            retry = int((_day_start(now) + timedelta(days=1) - now).total_seconds())
            raise QuotaExceeded(
                f"سهمیهٔ گفتگوی امروز فروشگاه تمام شده است (حداکثر {plan.daily_turns} گفتگو در روز).",
                retry_after=max(retry, 1),
            )

        monthly = cls.month_usage(db, shop.id, now)
        if monthly.turns >= plan.monthly_turns:
            next_month = (_month_start(now) + timedelta(days=32)).replace(day=1)
            retry = int((next_month - now).total_seconds())
            raise QuotaExceeded(
                f"سهمیهٔ ماهانهٔ پلن «{plan.label}» تمام شده است. برای افزایش سهمیه با پشتیبانی تماس بگیرید.",
                retry_after=max(retry, 1),
            )

    @classmethod
    def reserve_turn(
        cls,
        db: Session,
        shop,
        conversation_id: int | None,
        channel,
        *,
        skip_rate: bool = False,
    ) -> UsageRecord:
        """Atomically checks the plan and writes a placeholder `turn` usage row before the LLM
        call. Holding the per-shop advisory lock only for the short check+insert window stops
        concurrent requests from both claiming the last quota slot; because the inserted row is
        what later checks count, the lock does not have to stay held during the LLM call.
        Callers finalize token counts/cost on the returned row, or delete it if the turn fails.
        `skip_rate` is used by the owner's playground (it still spends the shop's quota)."""
        cls._lock_shop(db, shop.id)
        cls.check(db, shop, None, enforce_rate=not skip_rate)
        record = UsageRecord(
            shop_id=shop.id,
            conversation_id=conversation_id,
            channel=channel,
            kind=TURN_KIND,
            prompt_tokens=0,
            completion_tokens=0,
            embedding_tokens=0,
        )
        db.add(record)
        db.commit()
        return record

    @staticmethod
    def release_turn(db: Session, record: UsageRecord | None) -> None:
        """Drops a reservation whose turn failed before producing a reply, giving the quota slot
        back. Best effort: the original error is what the caller should see."""
        if record is None:
            return
        try:
            db.rollback()
            db.delete(record)
            db.commit()
        except Exception:
            logger.exception("failed to release quota reservation %s", getattr(record, "id", None))
            try:
                db.rollback()
            except Exception:
                pass

    @staticmethod
    def conversation_spent(db: Session, conversation_id: int) -> bool:
        """True when this conversation reached its message or model-cost ceiling; the caller
        rolls the customer into a fresh conversation on the next turn."""
        turns = (
            db.scalar(
                select(func.count())
                .select_from(UsageRecord)
                .where(
                    UsageRecord.conversation_id == conversation_id,
                    UsageRecord.kind == TURN_KIND,
                )
            )
            or 0
        )
        if turns >= settings.max_turns_per_conversation:
            return True
        cost = (
            db.scalar(
                select(func.coalesce(func.sum(UsageRecord.cost_toman), 0)).where(
                    UsageRecord.conversation_id == conversation_id
                )
            )
            or 0
        )
        return float(cost) >= settings.max_cost_per_conversation_toman

    @staticmethod
    def _lock_shop(db: Session, shop_id: int) -> None:
        try:
            bind = db.get_bind()
        except Exception:  # unit-test fakes without a bind
            return
        if getattr(getattr(bind, "dialect", None), "name", "") != "postgresql":
            return
        db.execute(
            text("SELECT pg_advisory_xact_lock(:namespace, :shop_id)"),
            {"namespace": QUOTA_LOCK_NAMESPACE, "shop_id": int(shop_id)},
        )

    @staticmethod
    def _enforce_rate(shop, plan: Plan) -> None:
        key = f"rate:{shop.id}"
        try:
            client = get_redis_client()
            count = client.incr(key)
            ttl = client.ttl(key)
            if ttl is None or ttl < 0:
                client.expire(key, RATE_WINDOW_SECONDS)
                ttl = RATE_WINDOW_SECONDS
        except Exception:
            logger.warning("rate limit unavailable for shop %s; continuing", shop.id, exc_info=True)
            return

        if count > plan.turns_per_minute:
            raise QuotaExceeded(
                "تعداد پیام‌های فروشگاه در این دقیقه زیاد است؛ چند لحظه صبر کنید و دوباره بفرستید.",
                retry_after=int(ttl) if ttl and ttl > 0 else RATE_WINDOW_SECONDS,
            )

    @staticmethod
    def daily_turns(db: Session, shop_id: int, now: datetime | None = None) -> int:
        now = now or _utcnow()
        return (
            db.scalar(
                select(func.count())
                .select_from(UsageRecord)
                .where(
                    UsageRecord.shop_id == shop_id,
                    UsageRecord.kind == TURN_KIND,
                    UsageRecord.created_at >= _day_start(now),
                )
            )
            or 0
        )

    @staticmethod
    def month_usage(db: Session, shop_id: int, now: datetime | None = None) -> MonthUsage:
        now = now or _utcnow()
        turns, prompt_tokens, completion_tokens, cost_toman = db.execute(
            select(
                func.count().filter(UsageRecord.kind == TURN_KIND),
                func.coalesce(func.sum(UsageRecord.prompt_tokens), 0),
                func.coalesce(func.sum(UsageRecord.completion_tokens), 0),
                func.coalesce(func.sum(UsageRecord.cost_toman), 0),
            )
            .select_from(UsageRecord)
            .where(
                UsageRecord.shop_id == shop_id,
                UsageRecord.created_at >= _month_start(now),
            )
        ).one()
        return MonthUsage(
            turns=int(turns or 0),
            prompt_tokens=int(prompt_tokens or 0),
            completion_tokens=int(completion_tokens or 0),
            cost_toman=float(cost_toman or 0),
        )
