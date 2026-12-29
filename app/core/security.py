from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import settings

ALGORITHM = "HS256"
TOKEN_EXPIRY = timedelta(days=7)
ADMIN_TOKEN_EXPIRY = timedelta(hours=12)
ADMIN_SCOPE = "platform_admin"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(shop_id: int) -> str:
    payload = {
        "shop_id": shop_id,
        "exp": datetime.now(timezone.utc) + TOKEN_EXPIRY,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[ALGORITHM])
    return payload["shop_id"]


def create_platform_admin_token(admin_id: int) -> str:
    payload = {
        "admin_id": admin_id,
        "scope": ADMIN_SCOPE,
        "exp": datetime.now(timezone.utc) + ADMIN_TOKEN_EXPIRY,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=ALGORITHM)


def decode_platform_admin_token(token: str) -> int:
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[ALGORITHM])
    if payload.get("scope") != ADMIN_SCOPE or "admin_id" not in payload:
        raise ValueError("not a platform admin token")
    return int(payload["admin_id"])
