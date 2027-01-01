"""Integration tests against real Postgres (with pgvector) and Redis.

They are skipped unless RUN_INTEGRATION=1. With RUN_INTEGRATION=1 a missing TEST_DATABASE_URL
or an unreachable Redis/Postgres is a hard failure (not a silent skip), so CI cannot go green
without running them. They refuse to touch any database whose name is not `test`, `*_test` or
`*-test` — the suite truncates tables between tests.

Local run on Windows (after `docker compose up -d` and creating a `sales_assistant_test` DB):

    $env:RUN_INTEGRATION="1"
    $env:TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/sales_assistant_test"
    .venv\\Scripts\\python.exe -m unittest discover -s tests -p "test_integration*.py" -v
"""
import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from sqlalchemy import create_engine, inspect, select, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUN_INTEGRATION = os.environ.get("RUN_INTEGRATION") == "1"
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") if RUN_INTEGRATION else None

if RUN_INTEGRATION:
    _database_name = make_url(TEST_DATABASE_URL).database or ""
    if not (
        _database_name == "test"
        or _database_name.endswith("_test")
        or _database_name.endswith("-test")
    ):
        raise RuntimeError(
            f"refusing to run integration tests against database {_database_name!r}; "
            "the name must be 'test', end with '_test' or '-test'"
        )

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.plans import seed_default_plans  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import SessionLocal, engine  # noqa: E402
from app.db.models import (  # noqa: E402
    ChannelIdentity,
    ChannelType,
    Conversation,
    EndUser,
    Event,
    EventType,
    Faq,
    Lead,
    Plan,
    PlatformAdmin,
    Product,
    Shop,
    Subscription,
    UsageRecord,
)
from app.main import app  # noqa: E402

ALEMBIC_INI = PROJECT_ROOT / "alembic.ini"
TABLES_IN_TRUNCATE_ORDER = (
    "usage_records",
    "events",
    "messages",
    "conversations",
    "channel_identities",
    "end_users",
    "shop_channels",
    "leads",
    "subscriptions",
    "plans",
    "platform_admins",
    "products",
    "faqs",
    "shops",
)
_ADMIN_PASSWORD = "AdminPass123!"
_admin_hash_cache: str | None = None


def _admin_password_hash() -> str:
    # bcrypt is intentionally slow; hash once per test process instead of once per test.
    global _admin_hash_cache
    if _admin_hash_cache is None:
        _admin_hash_cache = hash_password(_ADMIN_PASSWORD)
    return _admin_hash_cache

requires_integration = unittest.skipUnless(
    RUN_INTEGRATION, "integration tests disabled; set RUN_INTEGRATION=1"
)


def _alembic_config() -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    return config


def _ensure_database() -> None:
    url = make_url(TEST_DATABASE_URL)
    admin_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url.database},
            ).scalar()
            if not exists:
                safe_name = (url.database or "").replace('"', '""')
                conn.execute(text(f'CREATE DATABASE "{safe_name}"'))
    finally:
        admin_engine.dispose()


def setUpModule() -> None:
    if not RUN_INTEGRATION:
        return
    _ensure_database()
    command.upgrade(_alembic_config(), "head")

    from app.core.redis_client import get_redis_client

    try:
        get_redis_client().ping()
    except Exception as exc:  # pragma: no cover - environment guard
        # Must fail, not skip: a broken Redis service has to turn the integration step red.
        raise RuntimeError(f"Redis is not reachable for integration tests: {exc}") from exc


@requires_integration
class IntegrationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        with engine.begin() as conn:
            conn.execute(
                text(f"TRUNCATE {', '.join(TABLES_IN_TRUNCATE_ORDER)} RESTART IDENTITY CASCADE")
            )

        from app.api import widget as widget_api
        from app.core.redis_client import get_redis_client

        widget_api._last_turn_at.clear()
        get_redis_client().flushdb()

        with SessionLocal() as session:
            seed_default_plans(session)
            shop = Shop(
                slug="test-shop",
                name="فروشگاه تست",
                welcome_message="سلام از فروشگاه تست",
            )
            session.add(shop)
            admin = PlatformAdmin(username="admin", hashed_password=_admin_password_hash())
            session.add(admin)
            session.commit()
            self.shop_id = shop.id
            self.admin_id = admin.id

        self.client = TestClient(app)

    def _auth_headers(self) -> dict[str, str]:
        from app.core.security import create_access_token

        return {"Authorization": f"Bearer {create_access_token(self.shop_id)}"}

    def _platform_headers(self) -> dict[str, str]:
        from app.core.security import create_platform_admin_token

        return {"Authorization": f"Bearer {create_platform_admin_token(self.admin_id)}"}

    def _open_session(self) -> dict:
        response = self.client.get("/api/widget/test-shop/session")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()


class WidgetFlowTest(IntegrationTestCase):
    def test_session_reuses_conversation_and_records_usage(self) -> None:
        first = self._open_session()
        second = self._open_session()

        self.assertEqual(first["conversation_id"], second["conversation_id"])
        self.assertEqual(first["message"], "سلام از فروشگاه تست")
        self.assertTrue(first["visitor_token"])
        self.assertEqual(first["max_message_chars"], 1500)

        with SessionLocal() as session:
            self.assertEqual(session.query(EndUser).count(), 1)
            self.assertEqual(session.query(ChannelIdentity).count(), 1)
            self.assertEqual(session.query(Conversation).count(), 1)
            records = session.query(UsageRecord).all()
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].kind, "welcome")
            self.assertEqual(records[0].channel, ChannelType.web)

        # The welcome record is kept for token accounting but does not consume message quota.
        usage = self.client.get("/api/usage", headers=self._auth_headers()).json()
        self.assertEqual(usage["month"]["turns"], 0)
        self.assertEqual(usage["remaining_turns"], 500)
        self.assertEqual(usage["month"]["cost_toman"], 0.0)

    def test_visitor_token_header_keeps_identity_without_cookies(self) -> None:
        first = self._open_session()
        cookieless = TestClient(app)

        response = cookieless.get(
            "/api/widget/test-shop/session",
            headers={"X-Visitor-Token": first["visitor_token"]},
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["conversation_id"], first["conversation_id"])
        with SessionLocal() as session:
            self.assertEqual(session.query(ChannelIdentity).count(), 1)

    def test_widget_appearance_settings_and_config_endpoint(self) -> None:
        defaults = self.client.get("/api/shop/channels/web", headers=self._auth_headers()).json()
        self.assertEqual(defaults["widget_color"], "#c05a2e")
        self.assertEqual(defaults["widget_position"], "right")

        update = self.client.put(
            "/api/shop/channels/web",
            headers=self._auth_headers(),
            json={
                "is_active": True,
                "allowed_origins": ["https://shop.example.com"],
                "widget_color": "#1F4E5A",
                "widget_position": "left",
            },
        )
        self.assertEqual(update.status_code, 200, update.text)
        self.assertEqual(update.json()["widget_color"], "#1f4e5a")
        self.assertEqual(update.json()["widget_position"], "left")

        config = self.client.get(
            "/api/widget/test-shop/config", headers={"Origin": "https://shop.example.com"}
        )
        self.assertEqual(config.status_code, 200, config.text)
        self.assertEqual(
            config.json(),
            {
                "shop_name": "فروشگاه تست",
                "logo_url": None,
                "widget_color": "#1f4e5a",
                "widget_position": "left",
            },
        )

        # Omitting appearance fields keeps the saved values.
        kept = self.client.put(
            "/api/shop/channels/web",
            headers=self._auth_headers(),
            json={"is_active": True, "allowed_origins": ["https://shop.example.com"]},
        )
        self.assertEqual(kept.json()["widget_color"], "#1f4e5a")
        self.assertEqual(kept.json()["widget_position"], "left")

        for bad in (
            {"widget_color": "red"},
            {"widget_color": "#12345"},
            {"widget_position": "top"},
        ):
            with self.subTest(bad=bad):
                rejected = self.client.put(
                    "/api/shop/channels/web",
                    headers=self._auth_headers(),
                    json={"is_active": True, "allowed_origins": [], **bad},
                )
                self.assertEqual(rejected.status_code, 422, rejected.text)

    def test_session_returns_starter_messages_and_new_chat_starts_fresh_conversation(self) -> None:
        with SessionLocal() as session:
            shop = session.get(Shop, self.shop_id)
            shop.starter_messages = [
                "تخفیف دارید؟",
                "هزینهٔ ارسال چقدر است؟",
                "How can I help you?",
            ]
            session.commit()

        first = self._open_session()
        self.assertEqual(
            first["starter_messages"], ["تخفیف دارید؟", "هزینهٔ ارسال چقدر است؟"]
        )
        self.assertEqual(first["widget_color"], "#c05a2e")

        new_chat = self.client.post(
            "/api/widget/test-shop/new",
            headers={"X-Visitor-Token": first["visitor_token"]},
        )
        self.assertEqual(new_chat.status_code, 200, new_chat.text)
        data = new_chat.json()
        self.assertNotEqual(data["conversation_id"], first["conversation_id"])
        self.assertEqual(data["message"], "سلام از فروشگاه تست")
        self.assertEqual(
            data["starter_messages"], ["تخفیف دارید؟", "هزینهٔ ارسال چقدر است؟"]
        )

        resumed = self.client.get(
            "/api/widget/test-shop/session",
            headers={"X-Visitor-Token": data["visitor_token"]},
        ).json()
        self.assertEqual(resumed["conversation_id"], data["conversation_id"])

    def test_session_falls_back_when_welcome_llm_is_unavailable(self) -> None:
        from app.core.chat import DEFAULT_WELCOME

        with SessionLocal() as session:
            shop = session.get(Shop, self.shop_id)
            shop.welcome_message = ""
            session.commit()

        with patch("app.core.chat.complete", side_effect=RuntimeError("gateway unavailable")):
            response = self.client.get("/api/widget/test-shop/session")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["message"], DEFAULT_WELCOME)
        with SessionLocal() as session:
            self.assertEqual(session.query(Conversation).count(), 1)
            self.assertEqual(session.query(UsageRecord).count(), 1)

    def test_message_records_turn_usage(self) -> None:
        session_payload = self._open_session()
        conversation_id = session_payload["conversation_id"]

        with patch("app.core.chat.run_turn", return_value="پاسخ تست") as run_turn:
            response = self.client.post(
                "/api/widget/test-shop/message", json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["message"], "پاسخ تست")
        run_turn.assert_called_once()

        with SessionLocal() as session:
            records = session.query(UsageRecord).all()
            kinds = sorted(record.kind for record in records)
            turn = next(record for record in records if record.kind == "turn")
            self.assertEqual(turn.conversation_id, conversation_id)
            self.assertEqual(turn.channel, ChannelType.web)
        self.assertEqual(kinds, ["turn", "welcome"])

    def test_usage_api_reports_plan_and_totals(self) -> None:
        self._open_session()
        with SessionLocal() as session:
            session.add_all(
                [
                    UsageRecord(
                        shop_id=self.shop_id,
                        channel=ChannelType.web,
                        kind="turn",
                        prompt_tokens=100,
                        completion_tokens=20,
                        cost_toman=Decimal("10.50"),
                    ),
                    UsageRecord(
                        shop_id=self.shop_id,
                        channel=ChannelType.telegram,
                        kind="turn",
                        prompt_tokens=50,
                        completion_tokens=5,
                        cost_toman=Decimal("2.25"),
                    ),
                ]
            )
            session.commit()

        response = self.client.get("/api/usage", headers=self._auth_headers())

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["plan"], "free")
        # The welcome row is excluded from turns/per-channel counts but its (zero) tokens are in
        # the month totals along with both turn rows.
        self.assertEqual(body["month"]["turns"], 2)
        self.assertEqual(body["month"]["total_tokens"], 175)
        self.assertEqual(body["month"]["cost_toman"], 12.75)
        self.assertEqual(body["by_channel"], {"web": 1, "telegram": 1})
        self.assertEqual(len(body["daily"]), 14)
        self.assertEqual(body["remaining_turns"], 498)

    def test_usage_api_requires_auth(self) -> None:
        response = self.client.get("/api/usage")
        self.assertEqual(response.status_code, 401)

    def test_disabled_web_channel_blocks_widget_and_embed(self) -> None:
        update = self.client.put(
            "/api/shop/channels/web",
            headers=self._auth_headers(),
            json={"is_active": False, "allowed_origins": ["https://shop.example.com"]},
        )
        self.assertEqual(update.status_code, 200, update.text)

        session = self.client.get("/api/widget/test-shop/session")
        self.assertEqual(session.status_code, 403)
        embed = self.client.get("/embed/test-shop")
        self.assertEqual(embed.status_code, 403)
        self.assertIn("غیرفعال", embed.text)

    def test_product_cards_include_signed_checkout_links(self) -> None:
        from app.api.widget import _product_cards
        from app.config import settings
        from app.core.checkout import verify_checkout

        with SessionLocal() as session:
            product = Product(
                shop_id=self.shop_id,
                slug="p-card",
                title="محصول تست",
                description="",
                price=120000,
                purchase_url="https://shop.example/p",
            )
            session.add(product)
            session.commit()
            cards = _product_cards(session, self.shop_id, [product.id], 42)

        self.assertEqual(len(cards), 1)
        parsed = urlsplit(cards[0].checkout_url)
        self.assertEqual(parsed.path, f"/r/p/{cards[0].id}")
        query = parse_qs(parsed.query)
        self.assertEqual(query["c"], ["42"])
        self.assertTrue(verify_checkout(cards[0].id, 42, query["t"][0], settings.jwt_secret_key))


class CheckoutRedirectTest(IntegrationTestCase):
    def test_click_is_recorded_only_with_a_valid_token(self) -> None:
        from app.config import settings
        from app.core.checkout import sign_checkout

        session_payload = self._open_session()
        conversation_id = session_payload["conversation_id"]
        with SessionLocal() as session:
            product = Product(
                shop_id=self.shop_id,
                slug="p-checkout",
                title="محصول",
                description="",
                price=5000,
                purchase_url="https://shop.example/p/1",
            )
            session.add(product)
            session.commit()
            product_id = product.id

        token = sign_checkout(product_id, conversation_id, settings.jwt_secret_key)
        ok = self.client.get(
            f"/r/p/{product_id}?c={conversation_id}&t={token}", follow_redirects=False
        )
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(ok.headers["location"], "https://shop.example/p/1")

        self.client.get(
            f"/r/p/{product_id}?c={conversation_id}&t=forged", follow_redirects=False
        )
        self.client.get(f"/r/p/{product_id}", follow_redirects=False)

        with SessionLocal() as session:
            clicks = (
                session.query(Event).filter(Event.type == EventType.purchase_click).all()
            )
            self.assertEqual(len(clicks), 1)
            self.assertEqual(clicks[0].conversation_id, conversation_id)
            self.assertEqual(clicks[0].metadata_["channel"], "web")

    def test_product_without_http_purchase_url_is_rejected(self) -> None:
        with SessionLocal() as session:
            product = Product(
                shop_id=self.shop_id,
                slug="p-empty",
                title="محصول",
                description="",
                price=5000,
                purchase_url="",
            )
            session.add(product)
            session.commit()
            product_id = product.id

        response = self.client.get(f"/r/p/{product_id}", follow_redirects=False)
        self.assertEqual(response.status_code, 404)


class QuotaTest(IntegrationTestCase):
    def test_daily_quota_blocks_before_the_llm_call(self) -> None:
        self._open_session()

        with SessionLocal() as session:
            session.add_all(
                [
                    UsageRecord(shop_id=self.shop_id, kind="turn")
                    for _ in range(50)  # the free plan's daily cap
                ]
            )
            session.commit()

        with patch("app.core.chat.run_turn", return_value="نباید صدا زده شود") as run_turn:
            response = self.client.post(
                "/api/widget/test-shop/message", json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 429, response.text)
        self.assertIn("امروز", response.json()["detail"])
        self.assertIn("Retry-After", response.headers)
        run_turn.assert_not_called()

    def test_welcome_messages_do_not_consume_turn_quota(self) -> None:
        self._open_session()
        with SessionLocal() as session:
            session.add_all(
                [UsageRecord(shop_id=self.shop_id, kind="turn") for _ in range(49)]
            )
            session.commit()

        # 49 real turns + this one = 50 (allowed); the welcome row must not push it over.
        with patch("app.core.chat.run_turn", return_value="پاسخ") as run_turn:
            response = self.client.post(
                "/api/widget/test-shop/message", json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 200, response.text)
        run_turn.assert_called_once()

        # The next message is now over the daily cap (bypass the 2s double-click cooldown).
        from app.api import widget as widget_api

        widget_api._last_turn_at.clear()
        with patch("app.core.chat.run_turn", return_value="نباید") as run_turn:
            second = self.client.post(
                "/api/widget/test-shop/message", json={"message": "باز هم سلام"}
            )
        self.assertEqual(second.status_code, 429, second.text)
        self.assertIn("امروز", second.json()["detail"])
        run_turn.assert_not_called()

    def test_failed_turn_releases_its_quota_reservation(self) -> None:
        self._open_session()
        with SessionLocal() as session:
            session.add_all(
                [UsageRecord(shop_id=self.shop_id, kind="turn") for _ in range(49)]
            )
            session.commit()

        with patch("app.core.chat.run_turn", side_effect=RuntimeError("llm down")):
            failed = self.client.post(
                "/api/widget/test-shop/message", json={"message": "سلام"}
            )
        self.assertEqual(failed.status_code, 503)

        with SessionLocal() as session:
            self.assertEqual(
                session.query(UsageRecord)
                .filter(UsageRecord.shop_id == self.shop_id, UsageRecord.kind == "turn")
                .count(),
                49,
            )

        # The slot was returned, so a retry still fits under the 50/day cap.
        with patch("app.core.chat.run_turn", return_value="پاسخ") as run_turn:
            retry = self.client.post(
                "/api/widget/test-shop/message", json={"message": "دوباره سلام"}
            )
        self.assertEqual(retry.status_code, 200, retry.text)
        run_turn.assert_called_once()

    def test_per_minute_limit_is_shared_through_redis(self) -> None:
        from app.core.chat import ChatService
        from app.core.plans import plan_for
        from app.core.quota import Admission, QuotaExceeded

        with SessionLocal() as session:
            shop = session.get(Shop, self.shop_id)
            identity = ChatService.get_or_create_identity(
                session, shop, ChannelType.web, "rate-limit-visitor"
            )
            session.commit()

            limit = plan_for(shop).turns_per_minute
            for _ in range(limit):
                Admission.check(session, shop, identity)

            with self.assertRaises(QuotaExceeded):
                Admission.check(session, shop, identity)

    def test_anonymous_session_spam_is_bounded_by_the_shop_rate_limit(self) -> None:
        from app.core.plans import plan_for

        with SessionLocal() as session:
            limit = plan_for(session.get(Shop, self.shop_id)).turns_per_minute

        statuses = []
        for _ in range(limit + 1):
            fresh_client = TestClient(app)  # no cookies, no visitor token
            statuses.append(fresh_client.get("/api/widget/test-shop/session").status_code)

        self.assertEqual(statuses[:limit], [200] * limit)
        self.assertEqual(statuses[limit], 429)


class OriginTest(IntegrationTestCase):
    def test_unknown_origin_is_rejected(self) -> None:
        response = self.client.get(
            "/api/widget/test-shop/session", headers={"Origin": "https://evil.example"}
        )
        self.assertEqual(response.status_code, 403)

    def test_configured_origin_is_allowed(self) -> None:
        update = self.client.put(
            "/api/shop/channels/web",
            headers=self._auth_headers(),
            json={"is_active": True, "allowed_origins": ["https://shop.example.com"]},
        )
        self.assertEqual(update.status_code, 200, update.text)

        allowed = self.client.get(
            "/api/widget/test-shop/session", headers={"Origin": "https://shop.example.com"}
        )
        self.assertEqual(allowed.status_code, 200, allowed.text)

        blocked = self.client.get(
            "/api/widget/test-shop/session", headers={"Origin": "https://other.example.com"}
        )
        self.assertEqual(blocked.status_code, 403)

    def test_invalid_origin_is_rejected_with_validation_error(self) -> None:
        for bad in ("example.com", "https://*", "https://shop.example;script-src *"):
            with self.subTest(origin=bad):
                response = self.client.put(
                    "/api/shop/channels/web",
                    headers=self._auth_headers(),
                    json={"is_active": True, "allowed_origins": [bad]},
                )
                self.assertEqual(response.status_code, 422, response.text)

    def test_embed_frame_ancestors_is_deny_by_default(self) -> None:
        response = self.client.get("/embed/test-shop")
        self.assertEqual(response.status_code, 200)
        csp = response.headers["content-security-policy"]
        self.assertIn("frame-ancestors 'self'", csp)
        self.assertNotIn("*", csp)

        self.client.put(
            "/api/shop/channels/web",
            headers=self._auth_headers(),
            json={"is_active": True, "allowed_origins": ["https://shop.example.com"]},
        )
        allowed = self.client.get("/embed/test-shop")
        self.assertIn(
            "frame-ancestors 'self' https://shop.example.com",
            allowed.headers["content-security-policy"],
        )

    def test_embed_is_a_friendly_page_for_unknown_shop(self) -> None:
        response = self.client.get("/embed/no-such-shop")
        self.assertEqual(response.status_code, 404)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertNotIn("detail", response.text)


class PlaygroundTest(IntegrationTestCase):
    def _create_product(self) -> int:
        with SessionLocal() as session:
            product = Product(
                shop_id=self.shop_id,
                slug="pg-product",
                title="محصول آزمایشگاه",
                description="",
                price=120000,
                purchase_url="https://shop.example/pg",
            )
            session.add(product)
            session.commit()
            return product.id

    def test_playground_turn_returns_debug_and_cost_but_stays_out_of_reports(self) -> None:
        from app.ai.usage import record_usage
        from app.core.catalog import track_event

        headers = self._auth_headers()
        unauthenticated = self.client.get("/api/playground/session")
        self.assertEqual(unauthenticated.status_code, 401)

        product_id = self._create_product()
        session_response = self.client.get("/api/playground/session", headers=headers)
        self.assertEqual(session_response.status_code, 200, session_response.text)
        session_body = session_response.json()
        self.assertEqual(session_body["message"], "سلام از فروشگاه تست")
        conversation_id = session_body["conversation_id"]

        def fake_turn(session, conversation, shop, user_text):
            record_usage(
                "gpt-4o-mini", SimpleNamespace(prompt_tokens=1000, completion_tokens=100)
            )
            track_event(
                session,
                shop.id,
                conversation.id,
                "product_view",
                metadata={"product_id": product_id},
            )
            conversation.state = {
                **(conversation.state or {}),
                "stage": "considering",
                "intent": "search_product",
                "explore_filters": {"max_price": 500000},
                "last_suggested_product_ids": [product_id],
            }
            return "پاسخ آزمایشگاه"

        with patch("app.core.chat.run_turn", side_effect=fake_turn):
            response = self.client.post(
                "/api/playground/message", headers=headers, json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["conversation_id"], conversation_id)
        self.assertEqual(body["message"], "پاسخ آزمایشگاه")
        self.assertEqual(body["mode"], "explore")
        self.assertEqual(body["stage"], "considering")
        self.assertEqual(body["state"]["intent"], "search_product")
        self.assertEqual(body["state"]["explore_filters"], {"max_price": 500000})
        self.assertEqual([p["id"] for p in body["products"]], [product_id])
        # 1000 prompt * $0.15/M + 100 completion * $0.60/M = $0.00021 * 300,000 = 63 toman.
        self.assertEqual(
            body["usage"],
            {
                "prompt_tokens": 1000,
                "completion_tokens": 100,
                "embedding_tokens": 0,
                "cost_toman": 63.0,
            },
        )

        with SessionLocal() as session:
            turn = (
                session.query(UsageRecord)
                .filter(UsageRecord.conversation_id == conversation_id, UsageRecord.kind == "turn")
                .one()
            )
            self.assertEqual(turn.cost_toman, Decimal("63.00"))
            self.assertEqual(turn.prompt_tokens, 1000)
            self.assertEqual(turn.completion_tokens, 100)

        # Playground conversations and their events never leak into customer-facing views.
        conversations = self.client.get("/api/conversations", headers=headers)
        self.assertEqual(conversations.status_code, 200)
        self.assertEqual(conversations.json(), [])
        detail = self.client.get(f"/api/conversations/{conversation_id}", headers=headers)
        self.assertEqual(detail.status_code, 404)

        summary = self.client.get("/api/reports/summary", headers=headers).json()
        self.assertEqual(summary["recent_conversations"], [])
        self.assertEqual(summary["event_counts"], {})
        view_stats = next(p for p in summary["products"] if p["product_id"] == product_id)
        self.assertEqual(view_stats["views"], 0)

        # The turn still counts against the shop's quota and cost for the month.
        usage = self.client.get("/api/usage", headers=headers).json()
        self.assertEqual(usage["month"]["turns"], 1)
        self.assertEqual(usage["month"]["cost_toman"], 63.0)
        self.assertEqual(usage["by_channel"], {"web": 1})

    def test_playground_reset_starts_a_new_conversation(self) -> None:
        headers = self._auth_headers()
        first = self.client.get("/api/playground/session", headers=headers).json()
        second = self.client.post("/api/playground/reset", headers=headers)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertNotEqual(second.json()["conversation_id"], first["conversation_id"])
        self.assertEqual(second.json()["message"], "سلام از فروشگاه تست")

    def test_conversation_rolls_over_after_turn_cap(self) -> None:
        from app.config import settings

        headers = self._auth_headers()
        first = self.client.get("/api/playground/session", headers=headers).json()[
            "conversation_id"
        ]

        with (
            patch.object(settings, "max_turns_per_conversation", 1),
            patch("app.core.chat.run_turn", return_value="پاسخ"),
        ):
            one = self.client.post(
                "/api/playground/message", headers=headers, json={"message": "پیام اول"}
            )
            two = self.client.post(
                "/api/playground/message", headers=headers, json={"message": "پیام دوم"}
            )

        self.assertEqual(one.status_code, 200, one.text)
        self.assertEqual(two.status_code, 200, two.text)
        self.assertEqual(one.json()["conversation_id"], first)
        rolled_id = two.json()["conversation_id"]
        self.assertNotEqual(rolled_id, first)

        with SessionLocal() as session:
            identity = (
                session.query(ChannelIdentity)
                .filter(
                    ChannelIdentity.shop_id == self.shop_id,
                    ChannelIdentity.channel == ChannelType.web,
                    ChannelIdentity.external_id == "playground",
                )
                .one()
            )
            self.assertEqual(identity.active_conversation_id, rolled_id)
            self.assertEqual(session.query(Conversation).count(), 2)

        # The session endpoint now continues the rolled-over conversation.
        reloaded = self.client.get("/api/playground/session", headers=headers).json()
        self.assertEqual(reloaded["conversation_id"], rolled_id)

    def test_conversation_rolls_over_after_cost_cap(self) -> None:
        from app.ai.pricing import toman_cost
        from app.ai.usage import record_usage
        from app.config import settings

        headers = self._auth_headers()
        first = self.client.get("/api/playground/session", headers=headers).json()[
            "conversation_id"
        ]

        def expensive_turn(*_args):
            record_usage(
                "gpt-4o-mini", SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=0)
            )
            return "پاسخ گران"

        # One 1M-prompt-token turn costs 45,000 toman with the default price table, far above
        # the 3,000-toman conversation ceiling, so the next message must roll over.
        self.assertEqual(float(toman_cost("gpt-4o-mini", 1_000_000, 0)), 45_000.0)
        with (
            patch.object(settings, "max_cost_per_conversation_toman", 3000.0),
            patch("app.core.chat.run_turn", side_effect=expensive_turn),
        ):
            one = self.client.post(
                "/api/playground/message", headers=headers, json={"message": "پیام اول"}
            )
            two = self.client.post(
                "/api/playground/message", headers=headers, json={"message": "پیام دوم"}
            )

        self.assertEqual(one.status_code, 200, one.text)
        self.assertEqual(two.status_code, 200, two.text)
        self.assertEqual(one.json()["conversation_id"], first)
        self.assertNotEqual(two.json()["conversation_id"], first)
        self.assertGreater(one.json()["usage"]["cost_toman"], 0)


class SummarizationTest(IntegrationTestCase):
    def test_long_conversation_is_summarized_and_summary_is_injected(self) -> None:
        from app.config import settings
        from app.orchestrator import graph as graph_module

        headers = self._auth_headers()
        self.client.get("/api/playground/session", headers=headers)

        captured: list[dict] = []

        def fake_invoke(turn_state, config=None):
            captured.append(turn_state)
            return {
                "messages": [{"role": "assistant", "content": "پاسخ تست"}],
                "mode": "explore",
                "stage": "browsing",
            }

        fake_graph = SimpleNamespace(invoke=fake_invoke)
        with (
            patch.object(settings, "summary_trigger_messages", 4),
            patch.object(settings, "summary_keep_recent", 2),
            patch("app.orchestrator.graph.complete", return_value="خلاصهٔ تست") as summarize,
            patch("app.orchestrator.graph._compiled_graph", fake_graph),
        ):
            for index in range(1, 5):
                response = self.client.post(
                    "/api/playground/message",
                    headers=headers,
                    json={"message": f"پیام مشتری {index}"},
                )
                self.assertEqual(response.status_code, 200, response.text)

        # Trigger is 4 messages / keep 2: before the 3rd send there are 5 messages (welcome +
        # 2 turns), so messages 1-3 are folded into the summary and 2 recent ones stay raw.
        summarize.assert_called_once()
        _prompt, _history, transcript = summarize.call_args.args
        self.assertIn("فروشنده: سلام از فروشگاه تست", transcript)
        self.assertIn("مشتری: پیام مشتری 1", transcript)
        self.assertNotIn("پیام مشتری 3", transcript)

        # Turn 3 prompt got the summary as a system message plus the two recent raw messages.
        third_messages = captured[2]["messages"]
        self.assertEqual(third_messages[0]["role"], "system")
        self.assertIn("خلاصهٔ تست", third_messages[0]["content"])
        raw_contents = [m["content"] for m in third_messages[1:-1]]
        self.assertEqual(raw_contents, ["پیام مشتری 2", "پاسخ تست"])
        # The summary call itself is not fed back to the graph as a normal message.
        self.assertEqual(captured[2]["summary"], "خلاصهٔ تست")

        # The 4th turn is still within the window: no new summary call, summary still injected.
        self.assertIn("خلاصهٔ تست", captured[3]["messages"][0]["content"])

        with SessionLocal() as session:
            conversation = (
                session.query(Conversation)
                .filter(Conversation.channel_identity_id.isnot(None))
                .order_by(Conversation.id.desc())
                .first()
            )
            self.assertEqual(conversation.state.get("summary"), "خلاصهٔ تست")
            self.assertEqual(conversation.state.get("summarized_until_id"), 3)


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


class StreamTest(IntegrationTestCase):
    def _create_product(self) -> int:
        with SessionLocal() as session:
            product = Product(
                shop_id=self.shop_id,
                slug="stream-product",
                title="محصول استریم",
                description="",
                price=120000,
                purchase_url="https://shop.example/stream",
            )
            session.add(product)
            session.commit()
            return product.id

    def test_widget_stream_emits_deltas_then_done_payload(self) -> None:
        from app.ai.streaming import emit_delta
        from app.ai.usage import record_usage

        self._open_session()
        product_id = self._create_product()

        def fake_turn(session, conversation, shop, user_text):
            emit_delta("سلام ")
            emit_delta("دنیا")
            record_usage(
                "gpt-4o-mini", SimpleNamespace(prompt_tokens=1000, completion_tokens=100)
            )
            conversation.state = {
                **(conversation.state or {}),
                "mode": "explore",
                "stage": "considering",
                "last_suggested_product_ids": [product_id],
            }
            return "سلام دنیا"

        with patch("app.core.chat.run_turn", side_effect=fake_turn):
            response = self.client.post(
                "/api/widget/test-shop/stream", json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/event-stream", response.headers["content-type"])
        events = _parse_sse(response.text)
        deltas = [data["text"] for name, data in events if name == "delta"]
        self.assertEqual(deltas, ["سلام ", "دنیا"])
        done = next(data for name, data in events if name == "done")
        self.assertEqual(done["message"], "سلام دنیا")
        self.assertEqual(done["mode"], "explore")
        self.assertEqual(done["stage"], "considering")
        self.assertEqual([p["id"] for p in done["products"]], [product_id])
        self.assertTrue(done["visitor_token"])
        self.assertEqual(
            done["usage"],
            {
                "prompt_tokens": 1000,
                "completion_tokens": 100,
                "embedding_tokens": 0,
                "cost_toman": 63.0,
            },
        )

        with SessionLocal() as session:
            turn = (
                session.query(UsageRecord)
                .filter(
                    UsageRecord.conversation_id == done["conversation_id"],
                    UsageRecord.kind == "turn",
                )
                .one()
            )
            self.assertEqual(turn.cost_toman, Decimal("63.00"))
            conversation = session.get(Conversation, done["conversation_id"])
            self.assertEqual(conversation.state["stage"], "considering")

    def test_widget_stream_reports_quota_as_an_sse_error_event(self) -> None:
        self._open_session()
        with SessionLocal() as session:
            session.add_all(
                [UsageRecord(shop_id=self.shop_id, kind="turn") for _ in range(50)]
            )
            session.commit()

        with patch("app.core.chat.run_turn", return_value="نباید") as run_turn:
            response = self.client.post(
                "/api/widget/test-shop/stream", json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 200, response.text)
        events = _parse_sse(response.text)
        self.assertEqual([name for name, _ in events], ["error"])
        detail = events[0][1]["detail"]
        self.assertIn("امروز", detail)
        self.assertIn("retry_after", events[0][1])
        run_turn.assert_not_called()

    def test_widget_stream_turn_failure_is_an_sse_error_event(self) -> None:
        self._open_session()
        with patch("app.core.chat.run_turn", side_effect=RuntimeError("llm down")):
            response = self.client.post(
                "/api/widget/test-shop/stream", json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 200, response.text)
        events = _parse_sse(response.text)
        self.assertEqual([name for name, _ in events], ["error"])
        self.assertIn("در دسترس نیست", events[0][1]["detail"])

    def test_playground_stream_emits_deltas_then_done_payload(self) -> None:
        from app.ai.streaming import emit_delta
        from app.ai.usage import record_usage

        headers = self._auth_headers()
        self.client.get("/api/playground/session", headers=headers)
        product_id = self._create_product()

        def fake_turn(session, conversation, shop, user_text):
            emit_delta("چند ")
            emit_delta("جمله")
            record_usage(
                "gpt-4o-mini", SimpleNamespace(prompt_tokens=1000, completion_tokens=100)
            )
            conversation.state = {
                **(conversation.state or {}),
                "stage": "ready_to_buy",
                "intent": "buy_intent",
                "last_suggested_product_ids": [product_id],
            }
            return "چند جمله"

        with patch("app.core.chat.run_turn", side_effect=fake_turn):
            response = self.client.post(
                "/api/playground/stream", headers=headers, json={"message": "سلام"}
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/event-stream", response.headers["content-type"])
        events = _parse_sse(response.text)
        self.assertEqual(
            [data["text"] for name, data in events if name == "delta"], ["چند ", "جمله"]
        )
        done = next(data for name, data in events if name == "done")
        self.assertEqual(done["message"], "چند جمله")
        self.assertEqual(done["stage"], "ready_to_buy")
        self.assertEqual(done["state"]["intent"], "buy_intent")
        self.assertEqual([p["id"] for p in done["products"]], [product_id])
        self.assertEqual(done["usage"]["cost_toman"], 63.0)


class PlatformPublicTest(IntegrationTestCase):
    def test_platform_and_shop_tokens_are_not_interchangeable(self) -> None:
        shop_headers = self._auth_headers()
        admin_headers = self._platform_headers()

        self.assertEqual(self.client.get("/api/platform/shops", headers=shop_headers).status_code, 401)
        self.assertEqual(self.client.get("/api/me", headers=admin_headers).status_code, 401)
        self.assertEqual(self.client.get("/api/platform/shops").status_code, 401)

        bad = self.client.post(
            "/api/platform/auth/login", json={"username": "admin", "password": "wrong-pass"}
        )
        self.assertEqual(bad.status_code, 401)

        good = self.client.post(
            "/api/platform/auth/login", json={"username": "admin", "password": "AdminPass123!"}
        )
        self.assertEqual(good.status_code, 200, good.text)
        token = good.json()["access_token"]
        me = self.client.get("/api/platform/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["username"], "admin")

    def test_public_plans_and_lead_flow(self) -> None:
        plans_resp = self.client.get("/api/public/plans")
        self.assertEqual(plans_resp.status_code, 200)
        plans = plans_resp.json()
        self.assertEqual([p["key"] for p in plans], ["free", "standard", "pro"])
        standard = next(p for p in plans if p["key"] == "standard")
        self.assertEqual(standard["price_1"], 990_000)
        self.assertEqual(standard["price_3"], round(990_000 * 3 * 0.90))
        self.assertEqual(standard["price_12"], round(990_000 * 12 * 0.75))

        bad = self.client.post(
            "/api/public/leads",
            json={
                "full_name": "علی رضایی",
                "mobile": "123",
                "shop_name": "فروشگاه من",
                "plan_key": "standard",
                "months": 1,
            },
        )
        self.assertEqual(bad.status_code, 422)

        bad_plan = self.client.post(
            "/api/public/leads",
            json={
                "full_name": "علی رضایی",
                "mobile": "09121234567",
                "shop_name": "فروشگاه من",
                "plan_key": "nope",
                "months": 1,
            },
        )
        self.assertEqual(bad_plan.status_code, 404)

        created = self.client.post(
            "/api/public/leads",
            json={
                "full_name": "علی رضایی",
                "mobile": "۰۹۱۲۱۲۳۴۵۶۷",
                "shop_name": "فروشگاه من",
                "plan_key": "standard",
                "months": 3,
                "message": "لطفاً تماس بگیرید",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["quoted_price_toman"], round(990_000 * 3 * 0.90))

        headers = self._platform_headers()
        leads = self.client.get("/api/platform/leads", headers=headers).json()
        self.assertEqual(len(leads), 1)
        lead = leads[0]
        self.assertEqual(lead["status"], "new")
        self.assertEqual(lead["mobile"], "09121234567")
        self.assertEqual(lead["quoted_price_toman"], round(990_000 * 3 * 0.90))

        updated = self.client.patch(
            f"/api/platform/leads/{lead['id']}",
            headers=headers,
            json={"status": "contacted", "admin_note": "تماس گرفته شد"},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["status"], "contacted")
        self.assertEqual(updated.json()["admin_note"], "تماس گرفته شد")

        invalid_status = self.client.patch(
            f"/api/platform/leads/{lead['id']}", headers=headers, json={"status": "unknown"}
        )
        self.assertEqual(invalid_status.status_code, 422)

    def test_subscription_activation_and_cancellation_change_effective_plan(self) -> None:
        shop_headers = self._auth_headers()
        admin_headers = self._platform_headers()

        before = self.client.get("/api/usage", headers=shop_headers).json()
        self.assertEqual(before["plan"], "free")
        self.assertEqual(before["limits"]["monthly_turns"], 500)
        self.assertIsNone(before["subscription_ends_at"])

        created = self.client.post(
            f"/api/platform/shops/{self.shop_id}/subscriptions",
            headers=admin_headers,
            json={"plan_key": "pro", "months": 12, "note": "کارت به کارت"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        sub = created.json()
        self.assertEqual(sub["plan_key"], "pro")
        self.assertEqual(sub["status"], "active")
        self.assertEqual(sub["monthly_turns"], 30_000)
        self.assertEqual(sub["price_toman"], round(2_990_000 * 12 * 0.70))

        after = self.client.get("/api/usage", headers=shop_headers).json()
        self.assertEqual(after["plan"], "pro")
        self.assertEqual(after["plan_label"], "حرفه‌ای")
        self.assertEqual(after["limits"]["monthly_turns"], 30_000)
        self.assertIsNotNone(after["subscription_ends_at"])
        with SessionLocal() as session:
            self.assertEqual(session.get(Shop, self.shop_id).plan, "pro")

        shops = self.client.get("/api/platform/shops", headers=admin_headers).json()
        row = next(shop for shop in shops if shop["id"] == self.shop_id)
        self.assertEqual(row["effective_plan"], "pro")
        self.assertIsNotNone(row["subscription"])
        self.assertEqual(row["subscription"]["id"], sub["id"])

        summary = self.client.get("/api/platform/summary", headers=admin_headers).json()
        self.assertEqual(summary["total_shops"], 1)
        self.assertEqual(summary["active_subscriptions"], 1)

        cancelled = self.client.post(
            f"/api/platform/subscriptions/{sub['id']}/cancel", headers=admin_headers
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        self.assertEqual(cancelled.json()["status"], "cancelled")

        reverted = self.client.get("/api/usage", headers=shop_headers).json()
        self.assertEqual(reverted["plan"], "free")
        self.assertEqual(reverted["limits"]["monthly_turns"], 500)
        self.assertIsNone(reverted["subscription_ends_at"])
        with SessionLocal() as session:
            self.assertEqual(session.get(Shop, self.shop_id).plan, "free")

    def test_expired_subscription_falls_back_to_free_plan(self) -> None:
        shop_headers = self._auth_headers()
        admin_headers = self._platform_headers()

        created = self.client.post(
            f"/api/platform/shops/{self.shop_id}/subscriptions",
            headers=admin_headers,
            json={"plan_key": "pro", "months": 1},
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(self.client.get("/api/usage", headers=shop_headers).json()["plan"], "pro")

        with SessionLocal() as session:
            sub = session.get(Subscription, created.json()["id"])
            now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            sub.starts_at = now_naive - timedelta(days=40)
            sub.ends_at = now_naive - timedelta(days=10)
            session.add(sub)
            session.commit()

        usage = self.client.get("/api/usage", headers=shop_headers).json()
        self.assertEqual(usage["plan"], "free")
        self.assertEqual(usage["limits"]["monthly_turns"], 500)
        self.assertIsNone(usage["subscription_ends_at"])

        shops = self.client.get("/api/platform/shops", headers=admin_headers).json()
        row = next(shop for shop in shops if shop["id"] == self.shop_id)
        self.assertEqual(row["effective_plan"], "free")
        self.assertIsNone(row["subscription"])
        summary = self.client.get("/api/platform/summary", headers=admin_headers).json()
        self.assertEqual(summary["active_subscriptions"], 0)

    def test_subscription_copies_limits_at_activation(self) -> None:
        admin_headers = self._platform_headers()
        shop_headers = self._auth_headers()

        created = self.client.post(
            f"/api/platform/shops/{self.shop_id}/subscriptions",
            headers=admin_headers,
            json={"plan_key": "standard", "months": 1},
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["monthly_turns"], 5_000)

        patched = self.client.patch(
            "/api/platform/plans/standard",
            headers=admin_headers,
            json={"monthly_turns": 7_000, "monthly_price_toman": 1_200_000},
        )
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertEqual(patched.json()["monthly_turns"], 7_000)
        self.assertEqual(patched.json()["price_1"], 1_200_000)

        # The existing subscription keeps the limits copied when it was activated.
        usage = self.client.get("/api/usage", headers=shop_headers).json()
        self.assertEqual(usage["limits"]["monthly_turns"], 5_000)

        with SessionLocal() as session:
            other = Shop(slug="other-shop", name="فروشگاه دوم")
            session.add(other)
            session.commit()
            other_id = other.id
        new_sub = self.client.post(
            f"/api/platform/shops/{other_id}/subscriptions",
            headers=admin_headers,
            json={"plan_key": "standard", "months": 1},
        )
        self.assertEqual(new_sub.status_code, 201, new_sub.text)
        self.assertEqual(new_sub.json()["monthly_turns"], 7_000)
        self.assertEqual(new_sub.json()["price_toman"], 1_200_000)

        plans = self.client.get("/api/platform/plans", headers=admin_headers).json()
        standard = next(p for p in plans if p["key"] == "standard")
        self.assertEqual(standard["active_subscriptions"], 2)

    def test_plan_limits_enforced_for_products_and_faqs(self) -> None:
        admin_headers = self._platform_headers()
        shop_headers = self._auth_headers()

        patched = self.client.patch(
            "/api/platform/plans/free",
            headers=admin_headers,
            json={"max_products": 1, "max_faqs": 1},
        )
        self.assertEqual(patched.status_code, 200, patched.text)

        product_payload = {
            "title": "محصول اول",
            "price": 100000,
            "purchase_url": "https://shop.example/p1",
            "description": "توضیح",
        }
        with patch("app.api.products.embed_text", return_value=[0.0] * 1536):
            first = self.client.post("/api/products", headers=shop_headers, json=product_payload)
            self.assertEqual(first.status_code, 201, first.text)
            second = self.client.post(
                "/api/products",
                headers=shop_headers,
                json={**product_payload, "title": "محصول دوم"},
            )
        self.assertEqual(second.status_code, 403, second.text)
        self.assertIn("سقف تعداد محصولات", second.json()["detail"])

        faq_payload = {"question": "ساعت کاری؟", "answer": "۹ تا ۱۸"}
        with patch("app.api.faqs.embed_text", return_value=[0.0] * 1536):
            first_faq = self.client.post("/api/faqs", headers=shop_headers, json=faq_payload)
            self.assertEqual(first_faq.status_code, 201, first_faq.text)
            second_faq = self.client.post(
                "/api/faqs", headers=shop_headers, json={**faq_payload, "question": "ارسال؟"}
            )
        self.assertEqual(second_faq.status_code, 403, second_faq.text)
        self.assertIn("سوالات متداول", second_faq.json()["detail"])

        # Upgrading the shop lifts the limits immediately.
        self.client.post(
            f"/api/platform/shops/{self.shop_id}/subscriptions",
            headers=admin_headers,
            json={"plan_key": "standard", "months": 1},
        )
        with patch("app.api.products.embed_text", return_value=[0.0] * 1536):
            third = self.client.post(
                "/api/products",
                headers=shop_headers,
                json={**product_payload, "title": "محصول دوم"},
            )
        self.assertEqual(third.status_code, 201, third.text)

        with SessionLocal() as session:
            self.assertEqual(session.query(Lead).count(), 0)
            self.assertEqual(session.query(Subscription).count(), 1)
            self.assertIsNotNone(session.scalar(select(Plan).where(Plan.key == "free")))


class OnboardingFlowTest(IntegrationTestCase):
    def _register(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/register",
            json={
                "shop_name": "فروشگاه آنبوردینگ",
                "email": email,
                "password": "StrongPass123",
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_new_shop_has_telegram_deep_link_and_onboarding_flag(self) -> None:
        from app.bot.handlers import resolve_start_payload
        from app.config import settings

        headers = self._register("onboard@example.com")
        me = self.client.get("/api/me", headers=headers)
        self.assertEqual(me.status_code, 200, me.text)
        shop_data = me.json()
        self.assertIsNone(shop_data["onboarding_completed_at"])
        self.assertNotIn("telegram_code", shop_data)

        with (
            patch.object(settings, "telegram_bot_username", "SalesBot"),
            patch.object(settings, "bale_bot_username", "BaleSalesBot"),
        ):
            tg = self.client.get("/api/shop/channels/telegram", headers=headers)
        self.assertEqual(tg.status_code, 200, tg.text)
        data = tg.json()
        self.assertEqual(data["bot_username"], "SalesBot")
        self.assertRegex(data["telegram_code"], r"^[0-9a-f]{10}$")
        self.assertEqual(
            data["start_link"], f"https://t.me/SalesBot?start={data['telegram_code']}"
        )
        self.assertEqual(data["bale_bot_username"], "BaleSalesBot")
        self.assertEqual(
            data["bale_start_link"],
            f"https://ble.ir/BaleSalesBot?start={data['telegram_code']}",
        )

        product_payload = {
            "title": "محصول آنبوردینگ",
            "price": 100000,
            "purchase_url": "https://shop.example/p1",
            "description": "توضیح",
        }
        with patch("app.api.products.embed_text", return_value=[0.0] * 1536):
            created = self.client.post("/api/products", headers=headers, json=product_payload)
        self.assertEqual(created.status_code, 201, created.text)
        product_slug = created.json()["slug"]

        with SessionLocal() as session:
            by_code = resolve_start_payload(session, data["telegram_code"])
            self.assertIsNotNone(by_code[0])
            self.assertEqual(by_code[0].id, shop_data["id"])
            self.assertIsNone(by_code[1])

            by_slug = resolve_start_payload(session, shop_data["slug"])
            self.assertIsNotNone(by_slug[0])
            self.assertEqual(by_slug[0].id, shop_data["id"])

            by_code_product = resolve_start_payload(
                session, f"{data['telegram_code']}__{product_slug}"
            )
            self.assertIsNotNone(by_code_product[1])
            self.assertEqual(by_code_product[1].slug, product_slug)

    def test_complete_onboarding_is_idempotent(self) -> None:
        headers = self._register("complete@example.com")
        first = self.client.post("/api/shop/onboarding/complete", headers=headers)
        self.assertEqual(first.status_code, 200, first.text)
        completed_at = first.json()["onboarding_completed_at"]
        self.assertIsNotNone(completed_at)

        second = self.client.post("/api/shop/onboarding/complete", headers=headers)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json()["onboarding_completed_at"], completed_at)

        me = self.client.get("/api/me", headers=headers).json()
        self.assertEqual(me["onboarding_completed_at"], completed_at)


class _BaleFakeAPI:
    """Collects outgoing Bale API calls; enough of the BaleAPI surface for the shared handlers."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.answers: list[tuple[str, str | None]] = []

    async def send_message(self, chat_id, text, reply_markup=None):
        self.calls.append(
            ("sendMessage", {"chat_id": chat_id, "text": text, "reply_markup": reply_markup})
        )
        return {"message_id": len(self.calls)}

    async def send_photo(self, chat_id, photo, caption=None, reply_markup=None):
        self.calls.append(
            ("sendPhoto", {"chat_id": chat_id, "photo": photo, "caption": caption})
        )
        return {"message_id": len(self.calls)}

    async def edit_message_reply_markup(self, chat_id, message_id, reply_markup=None):
        self.calls.append(
            (
                "editMessageReplyMarkup",
                {"chat_id": chat_id, "message_id": message_id, "reply_markup": reply_markup},
            )
        )
        return True

    async def answer_callback_query(self, callback_query_id, text=None):
        self.answers.append((callback_query_id, text))
        return True


class BaleBotFlowTest(IntegrationTestCase):
    def test_bale_start_message_usage_history_and_resume_callback(self) -> None:
        from app.bot import handlers as bot_handlers
        from app.bot.bale import BaleBotRunner

        with SessionLocal() as session:
            shop = session.get(Shop, self.shop_id)
            shop.telegram_code = "bale123456"
            session.commit()

        bot_handlers._last_message_at.clear()
        api = _BaleFakeAPI()
        runner = BaleBotRunner(api)

        def message_update(update_id: int, text: str, user_id: int = 777) -> dict:
            return {
                "update_id": update_id,
                "message": {
                    "message_id": 100 + update_id,
                    "from": {"id": user_id, "first_name": "مشتری", "last_name": "بله"},
                    "chat": {"id": user_id, "type": "private"},
                    "text": text,
                },
            }

        async def scenario() -> None:
            await runner.handle_update(message_update(1, "/start bale123456"))
            await runner.handle_update(message_update(2, "سلام"))
            await runner.handle_update(message_update(3, "/usage"))
            await runner.handle_update(message_update(4, "/history"))
            history_markup = api.calls[-1][1]["reply_markup"]
            button_data = history_markup["inline_keyboard"][0][0]["callback_data"]
            self.assertTrue(button_data.startswith("nav:resume:"))
            await runner.handle_update(
                {
                    "update_id": 5,
                    "callback_query": {
                        "id": "cbq-1",
                        "from": {"id": 777, "first_name": "مشتری"},
                        "message": {"message_id": 200, "chat": {"id": 777, "type": "private"}},
                        "data": button_data,
                    },
                }
            )

        with patch("app.core.chat.run_turn", return_value="پاسخ آزمایشی بله"):
            asyncio.run(scenario())

        sent_texts = [payload["text"] for name, payload in api.calls if name == "sendMessage"]
        self.assertEqual(sent_texts[0], "سلام از فروشگاه تست")
        self.assertIn("پاسخ آزمایشی بله", sent_texts)
        usage_text = next(text for text in sent_texts if "مصرف و سهمیه" in text)
        self.assertIn("پلن: رایگان", usage_text)
        self.assertTrue(any("یکی از گفتگوهای قبلی" in text for text in sent_texts))
        self.assertEqual(api.answers, [("cbq-1", None)])
        # BaleAPI turns the None markup into an empty inline keyboard on the wire (unit-tested in
        # test_bale_bot); the fake API below sees the proxy's raw argument.
        self.assertTrue(
            any(
                name == "editMessageReplyMarkup"
                and payload["reply_markup"] in (None, {"inline_keyboard": []})
                for name, payload in api.calls
            )
        )
        self.assertTrue(any("این گفتگو فعال شد" in text for text in sent_texts))

        with SessionLocal() as session:
            identity = session.query(ChannelIdentity).one()
            self.assertEqual(identity.channel, ChannelType.bale)
            self.assertEqual(identity.external_id, "777")
            end_user = session.get(EndUser, identity.end_user_id)
            self.assertEqual(end_user.display_name, "مشتری بله")
            conversations = session.query(Conversation).all()
            self.assertEqual(len(conversations), 1)
            self.assertEqual(conversations[0].telegram_user_id, 777)
            records = session.query(UsageRecord).all()
            kinds = sorted(record.kind for record in records)
            self.assertEqual(kinds, ["turn", "welcome"])
            self.assertTrue(all(record.channel == ChannelType.bale for record in records))


@requires_integration
class MigrationTest(unittest.TestCase):
    def test_database_is_at_head(self) -> None:
        head = ScriptDirectory.from_config(_alembic_config()).get_current_head()
        with engine.connect() as conn:
            current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        self.assertEqual(current, head)


@requires_integration
class SchemaTest(unittest.TestCase):
    def test_tables_exist(self) -> None:
        names = set(inspect(engine).get_table_names())
        self.assertTrue(
            {
                "usage_records",
                "channel_identities",
                "shop_channels",
                "plans",
                "subscriptions",
                "leads",
                "platform_admins",
            }
            <= names
        )


class MigrationDataTest(IntegrationTestCase):
    def test_upgrade_repairs_duplicate_slugs_and_backfills_legacy_conversations(self) -> None:
        config = _alembic_config()
        # 0008 is the migration that adds the unique slug constraint, so stop one revision
        # earlier to seed the pre-constraint schema with duplicates and legacy conversations.
        command.downgrade(config, "0007")
        try:
            long_slug = "s" * 64
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO shops (slug, name) VALUES ('mig-shop', 'Mig Shop')"))
                for slug in ("x", "x", "x-2", long_slug, long_slug):
                    conn.execute(
                        text(
                            "INSERT INTO products (shop_id, slug, title, description, price, purchase_url) "
                            "SELECT id, :slug, 't', '', 100, 'https://shop.example/p' "
                            "FROM shops WHERE slug = 'mig-shop'"
                        ),
                        {"slug": slug},
                    )
                for _ in range(2):
                    conn.execute(
                        text(
                            "INSERT INTO conversations (shop_id, telegram_user_id, mode) "
                            "SELECT id, 555, 'consultation' FROM shops WHERE slug = 'mig-shop'"
                        )
                    )
                conn.execute(
                    text(
                        "INSERT INTO conversations (shop_id, telegram_user_id, mode) "
                        "SELECT id, 777, 'consultation' FROM shops WHERE slug = 'mig-shop'"
                    )
                )

            command.upgrade(config, "head")

            with engine.connect() as conn:
                slugs = [
                    row[0]
                    for row in conn.execute(
                        text(
                            "SELECT p.slug FROM products p JOIN shops s ON s.id = p.shop_id "
                            "WHERE s.slug = 'mig-shop'"
                        )
                    )
                ]
                self.assertEqual(len(slugs), 5)
                self.assertEqual(len(set(slugs)), 5)
                self.assertTrue(all(len(slug) <= 64 for slug in slugs))
                self.assertIn("x-2", slugs)  # the pre-existing distinct slug is untouched

                rows = conn.execute(
                    text(
                        "SELECT c.telegram_user_id, count(*), count(DISTINCT c.channel_identity_id), "
                        "bool_and(c.channel_identity_id IS NOT NULL) "
                        "FROM conversations c JOIN shops s ON s.id = c.shop_id "
                        "WHERE s.slug = 'mig-shop' GROUP BY c.telegram_user_id "
                        "ORDER BY c.telegram_user_id"
                    )
                ).all()
                self.assertEqual(rows, [(555, 2, 1, True), (777, 1, 1, True)])

                identities = conn.execute(
                    text(
                        "SELECT count(*) FROM channel_identities ci JOIN shops s ON s.id = ci.shop_id "
                        "WHERE s.slug = 'mig-shop'"
                    )
                ).scalar()
                self.assertEqual(identities, 2)

                plan = conn.execute(
                    text("SELECT plan FROM shops WHERE slug = 'mig-shop'")
                ).scalar()
                self.assertEqual(plan, "free")
        finally:
            command.upgrade(config, "head")


if __name__ == "__main__":
    unittest.main()
