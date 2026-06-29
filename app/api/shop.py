from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop
from app.core.shop_cache import ShopConfigCache
from app.db.base import get_session
from app.db.models import Shop

router = APIRouter(prefix="/api", tags=["shop"])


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
