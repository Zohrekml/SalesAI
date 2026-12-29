import logging
import re

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.plans import ALLOWED_DURATIONS_MONTHS, plan_from_row, price_for_plan
from app.core.redis_client import get_redis_client
from app.db.base import get_session
from app.db.models import Lead, Plan as PlanRow

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/public", tags=["public"])

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_DIGIT_MAP = str.maketrans(PERSIAN_DIGITS, "0123456789")
_MOBILE_RE = re.compile(r"^0?9\d{9}$")
LEADS_PER_IP_PER_HOUR = 5
LEAD_RATE_WINDOW_SECONDS = 3600


class PublicPlanOut(BaseModel):
    key: str
    name: str
    description: str
    monthly_price_toman: int
    discount_percent_3: int
    discount_percent_12: int
    monthly_turns: int
    daily_turns: int
    turns_per_minute: int
    max_products: int
    max_faqs: int
    max_broadcasts_per_month: int
    price_1: int
    price_3: int
    price_12: int


def _serialize_public_plan(row: PlanRow) -> PublicPlanOut:
    plan = plan_from_row(row)
    return PublicPlanOut(
        key=row.key,
        name=row.name,
        description=row.description or "",
        monthly_price_toman=row.monthly_price_toman,
        discount_percent_3=row.discount_percent_3,
        discount_percent_12=row.discount_percent_12,
        monthly_turns=row.monthly_turns,
        daily_turns=row.daily_turns,
        turns_per_minute=row.turns_per_minute,
        max_products=row.max_products,
        max_faqs=row.max_faqs,
        max_broadcasts_per_month=row.max_broadcasts_per_month,
        price_1=price_for_plan(plan, 1),
        price_3=price_for_plan(plan, 3),
        price_12=price_for_plan(plan, 12),
    )


@router.get("/plans", response_model=list[PublicPlanOut])
def list_public_plans(db: Session = Depends(get_session)):
    rows = db.scalars(
        select(PlanRow)
        .where(PlanRow.is_active.is_(True))
        .order_by(PlanRow.sort_order, PlanRow.id)
    ).all()
    return [_serialize_public_plan(row) for row in rows]


class LeadIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    mobile: str = Field(min_length=10, max_length=20)
    shop_name: str = Field(min_length=2, max_length=255)
    shop_url: str | None = Field(default=None, max_length=512)
    plan_key: str = Field(min_length=1, max_length=32)
    months: int = 1
    message: str = Field(default="", max_length=1000)

    @field_validator("full_name", "shop_name")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("این فیلد الزامی است")
        return value

    @field_validator("mobile")
    @classmethod
    def _valid_mobile(cls, value: str) -> str:
        normalized = value.translate(_DIGIT_MAP).strip()
        if not _MOBILE_RE.match(normalized):
            raise ValueError("شماره موبایل معتبر نیست (مثال: ۰۹۱۲۱۲۳۴۵۶۷)")
        return "0" + normalized if not normalized.startswith("0") else normalized

    @field_validator("months")
    @classmethod
    def _valid_months(cls, value: int) -> int:
        if value not in ALLOWED_DURATIONS_MONTHS:
            raise ValueError("مدت اشتراک باید ۱، ۳ یا ۱۲ ماه باشد")
        return value

    @field_validator("shop_url")
    @classmethod
    def _valid_shop_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("آدرس سایت باید با http:// یا https:// شروع شود")
        return value


class LeadCreatedOut(BaseModel):
    id: int
    quoted_price_toman: int
    message: str


def _check_lead_rate(request: Request) -> None:
    """Best-effort per-IP cap on public lead submissions (Redis errors fail open)."""
    client_host = request.client.host if request.client else "unknown"
    key = f"lead_rate:{client_host}"
    try:
        client = get_redis_client()
        count = client.incr(key)
        if count == 1 or (client.ttl(key) is None or client.ttl(key) < 0):
            client.expire(key, LEAD_RATE_WINDOW_SECONDS)
    except Exception:
        logger.warning("lead rate limiter unavailable; continuing", exc_info=True)
        return
    if count > LEADS_PER_IP_PER_HOUR:
        raise HTTPException(
            status_code=429,
            detail="تعداد درخواست‌های شما از این محدوده زیاد است؛ لطفاً بعداً دوباره تلاش کنید.",
        )


def _notify_lead_telegram(text: str) -> None:
    chat_id = settings.platform_admin_telegram_chat_id.strip()
    if not chat_id:
        return
    try:
        httpx.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            proxy=settings.telegram_proxy or None,
            timeout=8.0,
        )
    except Exception:
        logger.warning("failed to notify platform admin about a new lead", exc_info=True)


@router.post("/leads", response_model=LeadCreatedOut, status_code=201)
def create_lead(
    payload: LeadIn,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_session),
):
    _check_lead_rate(request)
    plan_row = db.scalar(
        select(PlanRow).where(PlanRow.key == payload.plan_key, PlanRow.is_active.is_(True))
    )
    if plan_row is None:
        raise HTTPException(status_code=404, detail="پلن انتخاب‌شده در دسترس نیست")

    quoted_price = price_for_plan(plan_from_row(plan_row), payload.months)
    lead = Lead(
        full_name=payload.full_name,
        mobile=payload.mobile,
        shop_name=payload.shop_name,
        shop_url=payload.shop_url,
        plan_key=payload.plan_key,
        months=payload.months,
        quoted_price_toman=quoted_price,
        message=payload.message.strip(),
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)

    plan_name = getattr(plan_row, "name", payload.plan_key)
    background_tasks.add_task(
        _notify_lead_telegram,
        "📩 درخواست جدید از صفحهٔ تعرفه\n"
        f"نام: {payload.full_name}\n"
        f"موبایل: {payload.mobile}\n"
        f"فروشگاه: {payload.shop_name}\n"
        f"پلن: {plan_name} ({payload.months} ماه) — {quoted_price:,} تومان",
    )
    return LeadCreatedOut(
        id=lead.id,
        quoted_price_toman=quoted_price,
        message="درخواست شما ثبت شد؛ به‌زودی برای هماهنگی با شما تماس می‌گیریم.",
    )
