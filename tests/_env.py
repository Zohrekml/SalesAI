"""Shared test environment bootstrap.

Every test module that imports `app.*` calls `setup_test_env()` before those imports, so the
environment is configured the same way regardless of which test module unittest imports first
(unit discovery imports `test_bot_errors` before `test_integration`, and previously that locked
Settings/engine onto the dummy DB even during an integration run).
"""
import os
from urllib.parse import urlsplit, urlunsplit

UNIT_TEST_SECRET = "unit-test-secret-key-A1b2C3d4E5f6G7h8I9j0"


def setup_test_env() -> None:
    os.environ.setdefault("OPENAI_API_KEY", "test-key")
    os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-token")
    os.environ.setdefault("JWT_SECRET_KEY", UNIT_TEST_SECRET)
    if os.environ.get("RUN_INTEGRATION") == "1":
        test_db = os.environ.get("TEST_DATABASE_URL")
        if not test_db:
            raise RuntimeError("RUN_INTEGRATION=1 requires TEST_DATABASE_URL to be set")
        os.environ["DATABASE_URL"] = test_db
        # Always force the dedicated Redis database so the integration suite's flushdb() can
        # never wipe the database configured in .env (even if REDIS_URL points at e.g. db 0/1).
        parts = urlsplit(os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
        os.environ["REDIS_URL"] = urlunsplit(parts._replace(path="/15"))
    else:
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test/test")
        os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
