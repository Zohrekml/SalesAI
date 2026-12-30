import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.core.shop_codes import generate_telegram_code
from app.db.base import get_session
from app.db.models import Shop

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str


class RegisterRequest(BaseModel):
    shop_name: str
    email: str
    password: str

    @field_validator("shop_name")
    @classmethod
    def shop_name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("نام فروشگاه را وارد کنید")
        return v.strip()

    @field_validator("email")
    @classmethod
    def email_format(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("ایمیل وارد شده معتبر نیست")
        return v

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("رمز عبور باید حداقل ۸ کاراکتر باشد")
        return v


def _generate_unique_slug(db: Session, shop_name: str) -> str:
    base = re.sub(r"\s+", " ", shop_name).strip() or "shop"
    slug = base
    suffix = 1
    while db.scalar(select(Shop).where(Shop.slug == slug)) is not None:
        suffix += 1
        slug = f"{base} {suffix}"
    return slug


@router.post("/register", response_model=LoginResponse)
def register(payload: RegisterRequest, db: Session = Depends(get_session)):
    existing = db.scalar(select(Shop).where(Shop.owner_email == payload.email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="فروشگاهی با این ایمیل قبلاً ثبت شده است")

    shop = Shop(
        slug=_generate_unique_slug(db, payload.shop_name),
        name=payload.shop_name,
        owner_email=payload.email,
        hashed_password=hash_password(payload.password),
        telegram_code=generate_telegram_code(db),
    )
    db.add(shop)
    db.commit()
    db.refresh(shop)

    return LoginResponse(access_token=create_access_token(shop.id))


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_session)):
    email = payload.email.strip().lower()
    shop = db.scalar(select(Shop).where(Shop.owner_email == email))
    if (
        shop is None
        or not shop.hashed_password
        or not verify_password(payload.password, shop.hashed_password)
    ):
        raise HTTPException(status_code=401, detail="ایمیل یا رمز عبور اشتباه است")

    return LoginResponse(access_token=create_access_token(shop.id))
