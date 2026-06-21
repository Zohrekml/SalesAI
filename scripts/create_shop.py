import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.db.models import Shop  # noqa: E402

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")


def create_shop(slug: str, name: str, email: str, password: str) -> None:
    session = SessionLocal()
    try:
        existing = session.scalar(
            select(Shop).where((Shop.slug == slug) | (Shop.owner_email == email))
        )
        if existing:
            print("فروشگاهی با این slug یا ایمیل از قبل وجود دارد.")
            return

        shop = Shop(
            slug=slug,
            name=name,
            owner_email=email,
            hashed_password=hash_password(password),
        )
        session.add(shop)
        session.commit()
        print(f"فروشگاه «{name}» با شناسه «{slug}» ساخته شد. حالا با همین ایمیل/رمز می‌توانید وارد پنل شوید.")
        print(f"لینک مشاوره عمومی: https://t.me/<bot_username>?start={slug}")
    finally:
        session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ساخت یک فروشگاه و مالک جدید")
    parser.add_argument("--slug", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args()
    create_shop(args.slug, args.name, args.email, args.password)
