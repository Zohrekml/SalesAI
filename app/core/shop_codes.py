import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Shop


def new_telegram_code() -> str:
    """A random 10-char lowercase hex code; only characters Telegram allows in ?start= links."""
    return secrets.token_hex(5)


def generate_telegram_code(db: Session) -> str:
    for _ in range(10):
        code = new_telegram_code()
        if db.scalar(select(Shop.id).where(Shop.telegram_code == code)) is None:
            return code
    raise RuntimeError("could not generate a unique telegram code")
