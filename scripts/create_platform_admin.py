"""Create or update a platform admin (operator of the platform itself).

Usage (from the project root):
    .venv\\Scripts\\python.exe scripts\\create_platform_admin.py --username admin --password "YourPass123"
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except Exception:
    pass

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.db.models import PlatformAdmin  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or update a platform admin account")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args()

    username = args.username.strip().lower()
    password = args.password
    if len(username) < 3:
        print("username must be at least 3 characters")
        return 1
    if len(password) < 8:
        print("password must be at least 8 characters")
        return 1

    with SessionLocal() as session:
        admin = session.scalar(select(PlatformAdmin).where(PlatformAdmin.username == username))
        if admin is None:
            admin = PlatformAdmin(username=username, hashed_password=hash_password(password))
            session.add(admin)
            action = "created"
        else:
            admin.hashed_password = hash_password(password)
            admin.is_active = True
            session.add(admin)
            action = "updated"
        session.commit()
    print(f"platform admin '{username}' {action}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
