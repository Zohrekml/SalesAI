from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.security import decode_access_token, decode_platform_admin_token
from app.db.base import get_session
from app.db.models import PlatformAdmin, Shop


def get_current_shop(
    authorization: str | None = Header(None), db: Session = Depends(get_session)
) -> Shop:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="توکن احراز هویت ارسال نشده")

    token = authorization.removeprefix("Bearer ").strip()
    try:
        shop_id = decode_access_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="توکن نامعتبر یا منقضی شده است")

    shop = db.get(Shop, shop_id)
    if shop is None:
        raise HTTPException(status_code=401, detail="فروشگاه یافت نشد")
    return shop


def get_current_platform_admin(
    authorization: str | None = Header(None), db: Session = Depends(get_session)
) -> PlatformAdmin:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="وارد نشده‌اید")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        admin_id = decode_platform_admin_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="توکن نامعتبر است")
    admin = db.get(PlatformAdmin, admin_id)
    if admin is None or not admin.is_active:
        raise HTTPException(status_code=401, detail="دسترسی مدیر پلتفرم معتبر نیست")
    return admin
