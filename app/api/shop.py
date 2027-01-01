import logging
from datetime import datetime, timezone
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop
from app.config import settings
from app.core.origins import normalize_origin
from app.core.redis_client import get_redis_client
from app.core.shop_cache import ShopConfigCache
from app.core.shop_codes import generate_telegram_code
from app.core.widget_settings import (
    DEFAULT_WIDGET_COLOR,
    DEFAULT_WIDGET_POSITION,
    WIDGET_POSITIONS,
    normalize_widget_color,
    widget_settings_from_config,
)
from app.db.base import get_session
from app.db.models import ChannelType, Shop, ShopChannel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["shop"])

MAX_ALLOWED_ORIGINS = 20

TELEGRAM_USERNAME_CACHE_KEY = "telegram:bot_username"
TELEGRAM_USERNAME_TTL_SECONDS = 3600
TELEGRAM_USERNAME_NEGATIVE_TTL_SECONDS = 120


class ShopOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    tone_style: str
    owner_email: str | None
    logo_url: str | None
    description: str
    categories: list[str]
    support_info: str
    welcome_message: str
    smart_engagement_enabled: bool
    starter_messages: list[str]
    specialties: list[str]
    communication_rules: str
    onboarding_completed_at: datetime | None = None


class ShopUpdate(BaseModel):
    name: str | None = None
    tone_style: str | None = None
    logo_url: str | None = None
    description: str | None = None
    categories: list[str] | None = None
    support_info: str | None = None
    welcome_message: str | None = None
    smart_engagement_enabled: bool | None = None
    starter_messages: list[str] | None = None
    specialties: list[str] | None = None
    communication_rules: str | None = None


@router.get("/me", response_model=ShopOut)
def get_me(shop: Shop = Depends(get_current_shop)):
    return shop


@router.patch("/shop", response_model=ShopOut)
def update_shop(
    payload: ShopUpdate,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(shop, field, value)
    db.add(shop)
    db.commit()
    db.refresh(shop)
    ShopConfigCache.invalidate(shop.id)
    return shop


class WebChannelOut(BaseModel):
    is_active: bool
    allowed_origins: list[str]
    public_base_url: str
    widget_color: str = DEFAULT_WIDGET_COLOR
    widget_position: str = DEFAULT_WIDGET_POSITION


class WebChannelUpdate(BaseModel):
    is_active: bool = True
    allowed_origins: list[str] = []
    widget_color: str | None = None
    widget_position: str | None = None

    @field_validator("allowed_origins")
    @classmethod
    def only_bare_origins(cls, values: list[str]) -> list[str]:
        if len(values) > MAX_ALLOWED_ORIGINS:
            raise ValueError(f"حداکثر {MAX_ALLOWED_ORIGINS} دامنه مجاز است.")
        normalized: list[str] = []
        for value in values:
            origin = normalize_origin(value)
            if origin is None:
                raise ValueError(f"آدرس نامعتبر است: {value}")
            if origin not in normalized:
                normalized.append(origin)
        return normalized

    @field_validator("widget_color")
    @classmethod
    def valid_widget_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = normalize_widget_color(value)
        if normalized is None:
            raise ValueError("رنگ ویجت باید کد رنگ شش‌رقمی مثل #C05A2E باشد")
        return normalized

    @field_validator("widget_position")
    @classmethod
    def valid_widget_position(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in WIDGET_POSITIONS:
            raise ValueError("موقعیت ویجت باید left یا right باشد")
        return value


def _web_channel(db: Session, shop_id: int) -> ShopChannel | None:
    return db.scalar(
        select(ShopChannel).where(
            ShopChannel.shop_id == shop_id, ShopChannel.channel == ChannelType.web
        )
    )


def _web_channel_out(channel: ShopChannel | None) -> WebChannelOut:
    if channel is None:
        return WebChannelOut(
            is_active=True,
            allowed_origins=[],
            public_base_url=settings.public_base_url,
            widget_color=DEFAULT_WIDGET_COLOR,
            widget_position=DEFAULT_WIDGET_POSITION,
        )
    color, position = widget_settings_from_config(channel.config)
    return WebChannelOut(
        is_active=channel.is_active,
        allowed_origins=list(channel.allowed_origins or []),
        public_base_url=settings.public_base_url,
        widget_color=color,
        widget_position=position,
    )


def _apply_web_channel_update(channel: ShopChannel, payload: WebChannelUpdate) -> None:
    channel.is_active = payload.is_active
    channel.allowed_origins = payload.allowed_origins
    if payload.widget_color is not None or payload.widget_position is not None:
        config = dict(channel.config or {})
        if payload.widget_color is not None:
            config["widget_color"] = payload.widget_color
        if payload.widget_position is not None:
            config["widget_position"] = payload.widget_position
        channel.config = config


@router.get("/shop/channels/web", response_model=WebChannelOut)
def get_web_channel(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    return _web_channel_out(_web_channel(db, shop.id))


@router.put("/shop/channels/web", response_model=WebChannelOut)
def update_web_channel(
    payload: WebChannelUpdate,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    channel = _web_channel(db, shop.id)
    if channel is None:
        channel = ShopChannel(
            shop_id=shop.id, channel=ChannelType.web, allowed_origins=[], config={}
        )
        db.add(channel)
    _apply_web_channel_update(channel, payload)
    try:
        db.commit()
    except IntegrityError:
        # Two concurrent first saves raced on uq_shop_channels_shop_channel; the other request
        # created the row, so update that one instead of failing.
        db.rollback()
        channel = _web_channel(db, shop.id)
        if channel is None:
            raise
        _apply_web_channel_update(channel, payload)
        db.commit()
    db.refresh(channel)
    return _web_channel_out(channel)


class TelegramChannelOut(BaseModel):
    bot_username: str | None
    telegram_code: str
    start_link: str | None
    shop_slug: str
    bale_bot_username: str | None = None
    bale_start_link: str | None = None


def _resolve_bot_username() -> str | None:
    """Bot username for deep links. Prefers the TELEGRAM_BOT_USERNAME setting; otherwise asks
    Telegram getMe (through TELEGRAM_PROXY when set) and caches the answer in Redis so the
    onboarding page never waits on Telegram more than once."""
    configured = settings.telegram_bot_username.strip().lstrip("@")
    if configured:
        return configured

    try:
        cached = get_redis_client().get(TELEGRAM_USERNAME_CACHE_KEY)
        if cached is not None:
            return cached or None
    except Exception:
        logger.debug("telegram username cache unavailable", exc_info=True)

    username: str | None = None
    token = (settings.telegram_bot_token or "").strip()
    if token:
        try:
            response = httpx.get(
                f"https://api.telegram.org/bot{token}/getMe",
                proxy=settings.telegram_proxy or None,
                timeout=2.5,
            )
            data = response.json()
            if data.get("ok") and data.get("result", {}).get("username"):
                username = str(data["result"]["username"]).lstrip("@")
        except Exception:
            logger.warning("could not resolve the Telegram bot username via getMe", exc_info=True)

    try:
        get_redis_client().setex(
            TELEGRAM_USERNAME_CACHE_KEY,
            TELEGRAM_USERNAME_TTL_SECONDS if username else TELEGRAM_USERNAME_NEGATIVE_TTL_SECONDS,
            username or "",
        )
    except Exception:
        logger.debug("telegram username cache write failed", exc_info=True)
    return username


@router.get("/shop/channels/telegram", response_model=TelegramChannelOut)
def get_telegram_channel(
    shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)
):
    if not shop.telegram_code:
        shop.telegram_code = generate_telegram_code(db)
        db.add(shop)
        db.commit()
        db.refresh(shop)

    username = _resolve_bot_username()
    start_link = (
        f"https://t.me/{username}?start={quote(shop.telegram_code)}" if username else None
    )
    bale_username = settings.bale_bot_username.strip().lstrip("@") or None
    bale_start_link = (
        f"https://ble.ir/{bale_username}?start={quote(shop.telegram_code)}"
        if bale_username
        else None
    )
    return TelegramChannelOut(
        bot_username=username,
        telegram_code=shop.telegram_code,
        start_link=start_link,
        shop_slug=shop.slug,
        bale_bot_username=bale_username,
        bale_start_link=bale_start_link,
    )


@router.post("/shop/onboarding/complete", response_model=ShopOut)
def complete_onboarding(
    shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)
):
    if shop.onboarding_completed_at is None:
        shop.onboarding_completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.add(shop)
        db.commit()
        db.refresh(shop)
    return shop
