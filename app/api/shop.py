from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop
from app.config import settings
from app.core.origins import normalize_origin
from app.core.shop_cache import ShopConfigCache
from app.db.base import get_session
from app.db.models import ChannelType, Shop, ShopChannel

router = APIRouter(prefix="/api", tags=["shop"])

MAX_ALLOWED_ORIGINS = 20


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


class WebChannelUpdate(BaseModel):
    is_active: bool = True
    allowed_origins: list[str] = []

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


def _web_channel(db: Session, shop_id: int) -> ShopChannel | None:
    return db.scalar(
        select(ShopChannel).where(
            ShopChannel.shop_id == shop_id, ShopChannel.channel == ChannelType.web
        )
    )


@router.get("/shop/channels/web", response_model=WebChannelOut)
def get_web_channel(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    channel = _web_channel(db, shop.id)
    if channel is None:
        return WebChannelOut(
            is_active=True, allowed_origins=[], public_base_url=settings.public_base_url
        )
    return WebChannelOut(
        is_active=channel.is_active,
        allowed_origins=list(channel.allowed_origins or []),
        public_base_url=settings.public_base_url,
    )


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
    channel.is_active = payload.is_active
    channel.allowed_origins = payload.allowed_origins
    try:
        db.commit()
    except IntegrityError:
        # Two concurrent first saves raced on uq_shop_channels_shop_channel; the other request
        # created the row, so update that one instead of failing.
        db.rollback()
        channel = _web_channel(db, shop.id)
        if channel is None:
            raise
        channel.is_active = payload.is_active
        channel.allowed_origins = payload.allowed_origins
        db.commit()
    db.refresh(channel)
    return WebChannelOut(
        is_active=channel.is_active,
        allowed_origins=list(channel.allowed_origins or []),
        public_base_url=settings.public_base_url,
    )
