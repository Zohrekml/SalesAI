from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_platform_admin
from app.core.plans import (
    ALLOWED_DURATIONS_MONTHS,
    effective_plan,
    plan_from_row,
    price_for_plan,
    subscription_window,
)
from app.core.quota import TURN_KIND
from app.core.security import create_platform_admin_token, verify_password
from app.db.base import get_session
from app.db.models import (
    Faq,
    Lead,
    Plan as PlanRow,
    PlatformAdmin,
    Product,
    Shop,
    Subscription,
    UsageRecord,
)

router = APIRouter(prefix="/api/platform", tags=["platform"])

LEAD_STATUSES = ("new", "contacted", "meeting", "paid", "rejected")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AdminLoginRequest(BaseModel):
    username: str
    password: str


@router.post("/auth/login")
def platform_login(payload: AdminLoginRequest, db: Session = Depends(get_session)):
    username = payload.username.strip().lower()
    admin = db.scalar(select(PlatformAdmin).where(PlatformAdmin.username == username))
    if (
        admin is None
        or not admin.is_active
        or not verify_password(payload.password, admin.hashed_password)
    ):
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است")
    return {"access_token": create_platform_admin_token(admin.id)}


@router.get("/me")
def platform_me(admin: PlatformAdmin = Depends(get_current_platform_admin)):
    return {"id": admin.id, "username": admin.username}


# ── Summary / shops ─────────────────────────────────────────────────────────────────────────


class PlatformSummaryOut(BaseModel):
    total_shops: int
    active_subscriptions: int
    new_leads: int
    month_turns: int
    month_cost_toman: float
    total_products: int


@router.get("/summary", response_model=PlatformSummaryOut)
def platform_summary(
    _admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    now = _utcnow()
    month_start = datetime(now.year, now.month, 1)
    total_shops = db.scalar(select(func.count()).select_from(Shop)) or 0
    active_subscriptions = (
        db.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(
                Subscription.status == "active",
                Subscription.starts_at <= now,
                Subscription.ends_at > now,
            )
        )
        or 0
    )
    new_leads = (
        db.scalar(select(func.count()).select_from(Lead).where(Lead.status == "new")) or 0
    )
    month_turns, month_cost = db.execute(
        select(
            func.count().filter(UsageRecord.kind == TURN_KIND),
            func.coalesce(func.sum(UsageRecord.cost_toman), 0),
        )
        .select_from(UsageRecord)
        .where(UsageRecord.created_at >= month_start)
    ).one()
    total_products = db.scalar(select(func.count()).select_from(Product)) or 0
    return PlatformSummaryOut(
        total_shops=int(total_shops),
        active_subscriptions=int(active_subscriptions),
        new_leads=int(new_leads),
        month_turns=int(month_turns or 0),
        month_cost_toman=round(float(month_cost or 0), 2),
        total_products=int(total_products),
    )


class SubscriptionOut(BaseModel):
    id: int
    shop_id: int
    plan_key: str
    plan_name: str
    months: int
    starts_at: str
    ends_at: str
    monthly_turns: int
    daily_turns: int
    turns_per_minute: int
    max_products: int
    max_faqs: int
    max_broadcasts_per_month: int
    price_toman: int
    status: str
    note: str
    created_at: str


def _subscription_out(sub: Subscription) -> SubscriptionOut:
    return SubscriptionOut(
        id=sub.id,
        shop_id=sub.shop_id,
        plan_key=sub.plan_key,
        plan_name=sub.plan_name,
        months=sub.months,
        starts_at=sub.starts_at.isoformat(),
        ends_at=sub.ends_at.isoformat(),
        monthly_turns=sub.monthly_turns,
        daily_turns=sub.daily_turns,
        turns_per_minute=sub.turns_per_minute,
        max_products=sub.max_products,
        max_faqs=sub.max_faqs,
        max_broadcasts_per_month=sub.max_broadcasts_per_month,
        price_toman=sub.price_toman,
        status=sub.status,
        note=sub.note or "",
        created_at=sub.created_at.isoformat(),
    )


class PlatformShopOut(BaseModel):
    id: int
    slug: str
    name: str
    owner_email: str | None
    legacy_plan: str
    effective_plan: str
    effective_plan_label: str
    subscription: SubscriptionOut | None
    month_turns: int
    month_cost_toman: float
    products_count: int
    faqs_count: int
    created_at: str


@router.get("/shops", response_model=list[PlatformShopOut])
def platform_shops(
    _admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    now = _utcnow()
    month_start = datetime(now.year, now.month, 1)
    shops = db.scalars(select(Shop).order_by(Shop.id.desc())).all()
    result: list[PlatformShopOut] = []
    for shop in shops:
        plan = effective_plan(db, shop)
        active = db.scalar(
            select(Subscription)
            .where(
                Subscription.shop_id == shop.id,
                Subscription.status == "active",
                Subscription.starts_at <= now,
                Subscription.ends_at > now,
            )
            .order_by(Subscription.ends_at.desc())
            .limit(1)
        )
        turns, cost = db.execute(
            select(
                func.count().filter(UsageRecord.kind == TURN_KIND),
                func.coalesce(func.sum(UsageRecord.cost_toman), 0),
            )
            .select_from(UsageRecord)
            .where(UsageRecord.shop_id == shop.id, UsageRecord.created_at >= month_start)
        ).one()
        products_count = (
            db.scalar(
                select(func.count()).select_from(Product).where(Product.shop_id == shop.id)
            )
            or 0
        )
        faqs_count = (
            db.scalar(select(func.count()).select_from(Faq).where(Faq.shop_id == shop.id)) or 0
        )
        result.append(
            PlatformShopOut(
                id=shop.id,
                slug=shop.slug,
                name=shop.name,
                owner_email=shop.owner_email,
                legacy_plan=shop.plan or "free",
                effective_plan=plan.name,
                effective_plan_label=plan.label,
                subscription=_subscription_out(active) if active is not None else None,
                month_turns=int(turns or 0),
                month_cost_toman=round(float(cost or 0), 2),
                products_count=int(products_count),
                faqs_count=int(faqs_count),
                created_at=shop.created_at.isoformat() if shop.created_at else "",
            )
        )
    return result


# ── Plans ───────────────────────────────────────────────────────────────────────────────────


class PlatformPlanOut(BaseModel):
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
    is_active: bool
    sort_order: int
    price_1: int
    price_3: int
    price_12: int
    active_subscriptions: int = 0


def _platform_plan_out(row: PlanRow, active_subscriptions: int = 0) -> PlatformPlanOut:
    plan = plan_from_row(row)
    return PlatformPlanOut(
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
        is_active=row.is_active,
        sort_order=row.sort_order,
        price_1=price_for_plan(plan, 1),
        price_3=price_for_plan(plan, 3),
        price_12=price_for_plan(plan, 12),
        active_subscriptions=active_subscriptions,
    )


@router.get("/plans", response_model=list[PlatformPlanOut])
def platform_plans(
    _admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    now = _utcnow()
    rows = db.scalars(select(PlanRow).order_by(PlanRow.sort_order, PlanRow.id)).all()
    counts = dict(
        db.execute(
            select(Subscription.plan_key, func.count())
            .where(
                Subscription.status == "active",
                Subscription.starts_at <= now,
                Subscription.ends_at > now,
            )
            .group_by(Subscription.plan_key)
        ).all()
    )
    return [_platform_plan_out(row, int(counts.get(row.key, 0))) for row in rows]


class PlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    monthly_price_toman: int | None = Field(default=None, ge=0)
    discount_percent_3: int | None = Field(default=None, ge=0, le=90)
    discount_percent_12: int | None = Field(default=None, ge=0, le=90)
    monthly_turns: int | None = Field(default=None, ge=1)
    daily_turns: int | None = Field(default=None, ge=1)
    turns_per_minute: int | None = Field(default=None, ge=1)
    max_products: int | None = Field(default=None, ge=0)
    max_faqs: int | None = Field(default=None, ge=0)
    max_broadcasts_per_month: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)


@router.patch("/plans/{plan_key}", response_model=PlatformPlanOut)
def platform_update_plan(
    plan_key: str,
    payload: PlanUpdate,
    _admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    row = db.scalar(select(PlanRow).where(PlanRow.key == plan_key))
    if row is None:
        raise HTTPException(status_code=404, detail="پلن پیدا نشد")
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if value is not None:
            setattr(row, field, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _platform_plan_out(row)


# ── Leads ───────────────────────────────────────────────────────────────────────────────────


class PlatformLeadOut(BaseModel):
    id: int
    full_name: str
    mobile: str
    shop_name: str
    shop_url: str | None
    plan_key: str
    months: int
    quoted_price_toman: int
    message: str
    status: str
    admin_note: str
    created_at: str


def _lead_out(lead: Lead) -> PlatformLeadOut:
    return PlatformLeadOut(
        id=lead.id,
        full_name=lead.full_name,
        mobile=lead.mobile,
        shop_name=lead.shop_name,
        shop_url=lead.shop_url,
        plan_key=lead.plan_key,
        months=lead.months,
        quoted_price_toman=lead.quoted_price_toman,
        message=lead.message or "",
        status=lead.status,
        admin_note=lead.admin_note or "",
        created_at=lead.created_at.isoformat() if lead.created_at else "",
    )


@router.get("/leads", response_model=list[PlatformLeadOut])
def platform_leads(
    status: str | None = None,
    _admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    stmt = select(Lead).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(200)
    if status:
        if status not in LEAD_STATUSES:
            raise HTTPException(status_code=422, detail="وضعیت نامعتبر است")
        stmt = stmt.where(Lead.status == status)
    return [_lead_out(lead) for lead in db.scalars(stmt).all()]


class LeadUpdate(BaseModel):
    status: str | None = None
    admin_note: str | None = Field(default=None, max_length=2000)


@router.patch("/leads/{lead_id}", response_model=PlatformLeadOut)
def platform_update_lead(
    lead_id: int,
    payload: LeadUpdate,
    _admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="درخواست پیدا نشد")
    if payload.status is not None:
        if payload.status not in LEAD_STATUSES:
            raise HTTPException(status_code=422, detail="وضعیت نامعتبر است")
        lead.status = payload.status
    if payload.admin_note is not None:
        lead.admin_note = payload.admin_note.strip()
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return _lead_out(lead)


# ── Subscriptions ───────────────────────────────────────────────────────────────────────────


class SubscriptionCreate(BaseModel):
    plan_key: str = Field(min_length=1, max_length=32)
    months: int = 1
    note: str = Field(default="", max_length=1000)
    price_toman: int | None = Field(default=None, ge=0)


@router.post("/shops/{shop_id}/subscriptions", response_model=SubscriptionOut, status_code=201)
def platform_activate_subscription(
    shop_id: int,
    payload: SubscriptionCreate,
    admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    if payload.months not in ALLOWED_DURATIONS_MONTHS:
        raise HTTPException(status_code=422, detail="مدت اشتراک باید ۱، ۳ یا ۱۲ ماه باشد")
    shop = db.get(Shop, shop_id)
    if shop is None:
        raise HTTPException(status_code=404, detail="فروشگاه پیدا نشد")
    plan_row = db.scalar(select(PlanRow).where(PlanRow.key == payload.plan_key))
    if plan_row is None:
        raise HTTPException(status_code=404, detail="پلن پیدا نشد")
    if not plan_row.is_active:
        raise HTTPException(status_code=400, detail="این پلن غیرفعال است")

    price = (
        payload.price_toman
        if payload.price_toman is not None
        else price_for_plan(plan_from_row(plan_row), payload.months)
    )
    now = _utcnow()
    previous_active = db.scalars(
        select(Subscription).where(
            Subscription.shop_id == shop.id, Subscription.status == "active"
        )
    ).all()
    for previous in previous_active:
        previous.status = "cancelled"

    starts_at, ends_at = subscription_window(payload.months, now)
    subscription = Subscription(
        shop_id=shop.id,
        plan_key=plan_row.key,
        plan_name=plan_row.name,
        months=payload.months,
        starts_at=starts_at,
        ends_at=ends_at,
        monthly_turns=plan_row.monthly_turns,
        daily_turns=plan_row.daily_turns,
        turns_per_minute=plan_row.turns_per_minute,
        max_products=plan_row.max_products,
        max_faqs=plan_row.max_faqs,
        max_broadcasts_per_month=plan_row.max_broadcasts_per_month,
        price_toman=price,
        status="active",
        note=payload.note.strip(),
        activated_by_admin_id=admin.id,
    )
    db.add(subscription)
    shop.plan = plan_row.key
    db.commit()
    db.refresh(subscription)
    return _subscription_out(subscription)


@router.post("/subscriptions/{subscription_id}/cancel", response_model=SubscriptionOut)
def platform_cancel_subscription(
    subscription_id: int,
    _admin: PlatformAdmin = Depends(get_current_platform_admin),
    db: Session = Depends(get_session),
):
    subscription = db.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=404, detail="اشتراک پیدا نشد")
    subscription.status = "cancelled"
    shop = db.get(Shop, subscription.shop_id)
    if shop is not None and shop.plan == subscription.plan_key:
        still_active = db.scalar(
            select(Subscription).where(
                Subscription.shop_id == shop.id,
                Subscription.status == "active",
                Subscription.id != subscription.id,
                Subscription.ends_at > _utcnow(),
            )
        )
        if still_active is None:
            shop.plan = "free"
    db.add(subscription)
    db.commit()
    db.refresh(subscription)
    return _subscription_out(subscription)
