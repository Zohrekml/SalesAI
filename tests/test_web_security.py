import sys
import unittest
from pathlib import Path

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.config import Settings  # noqa: E402
from app.core.checkout import sign_checkout, verify_checkout  # noqa: E402
from app.core.origins import is_origin_allowed, normalize_origin  # noqa: E402
from app.core.visitor import (  # noqa: E402
    cookie_name,
    new_visitor_id,
    sign_visitor_id,
    verify_visitor_id,
)

SECRET = "test-secret-with-enough-entropy-0123456789"


class OriginTest(unittest.TestCase):
    def test_normalizes_trailing_slash_and_default_port(self) -> None:
        self.assertEqual(normalize_origin("https://shop.example/"), "https://shop.example")
        self.assertEqual(normalize_origin("https://shop.example:443"), "https://shop.example")
        self.assertEqual(normalize_origin("HTTPS://Shop.Example:443/"), "https://shop.example")
        self.assertEqual(normalize_origin("http://localhost:3000"), "http://localhost:3000")

    def test_normalizes_ipv6_hosts_with_brackets(self) -> None:
        self.assertEqual(normalize_origin("http://[::1]:3000"), "http://[::1]:3000")

    def test_rejects_paths_and_queries(self) -> None:
        self.assertIsNone(normalize_origin("https://shop.example/cart"))
        self.assertIsNone(normalize_origin("https://shop.example?x=1"))
        self.assertIsNone(normalize_origin("ftp://shop.example"))
        self.assertIsNone(normalize_origin(""))

    def test_rejects_wildcards_injection_and_userinfo(self) -> None:
        self.assertIsNone(normalize_origin("https://*"))
        self.assertIsNone(normalize_origin("https://shop.example;script-src *"))
        self.assertIsNone(normalize_origin("https://shop.example extra"))
        self.assertIsNone(normalize_origin("https://user@shop.example"))
        self.assertIsNone(normalize_origin("https://shop.example.*"))

    def test_allows_embed_origin_and_configured_origins(self) -> None:
        self.assertTrue(
            is_origin_allowed("http://localhost:8000", "http://localhost:8000/", [])
        )
        self.assertTrue(
            is_origin_allowed(
                "https://shop.example", "http://localhost:8000", ["https://shop.example/"]
            )
        )

    def test_rejects_unknown_origin(self) -> None:
        self.assertFalse(
            is_origin_allowed("https://evil.example", "http://localhost:8000", ["https://shop.example"])
        )
        self.assertFalse(is_origin_allowed(None, "http://localhost:8000", []))
        self.assertFalse(is_origin_allowed("null", "http://localhost:8000", []))


class VisitorCookieTest(unittest.TestCase):
    def test_roundtrip(self) -> None:
        visitor_id = new_visitor_id()
        token = sign_visitor_id(visitor_id, SECRET, shop_id=1)
        self.assertEqual(verify_visitor_id(token, SECRET, shop_id=1), visitor_id)

    def test_tampered_token_is_rejected(self) -> None:
        visitor_id = new_visitor_id()
        token = sign_visitor_id(visitor_id, SECRET, shop_id=1)
        self.assertIsNone(verify_visitor_id(token + "x", SECRET, shop_id=1))
        self.assertIsNone(verify_visitor_id(token, "another-secret-0123456789abcdef", shop_id=1))

    def test_token_from_another_shop_is_rejected(self) -> None:
        visitor_id = new_visitor_id()
        token = sign_visitor_id(visitor_id, SECRET, shop_id=1)
        self.assertIsNone(verify_visitor_id(token, SECRET, shop_id=2))

    def test_malformed_tokens(self) -> None:
        self.assertIsNone(verify_visitor_id(None, SECRET, shop_id=1))
        self.assertIsNone(verify_visitor_id("no-dot", SECRET, shop_id=1))
        self.assertIsNone(verify_visitor_id(".abc", SECRET, shop_id=1))
        self.assertIsNone(verify_visitor_id("abc.é", SECRET, shop_id=1))

    def test_cookie_is_scoped_per_shop(self) -> None:
        self.assertNotEqual(cookie_name(1), cookie_name(2))


class CheckoutTokenTest(unittest.TestCase):
    def test_roundtrip_is_bound_to_product_and_conversation(self) -> None:
        token = sign_checkout(10, 20, SECRET)
        self.assertTrue(verify_checkout(10, 20, token, SECRET))
        self.assertFalse(verify_checkout(11, 20, token, SECRET))
        self.assertFalse(verify_checkout(10, 21, token, SECRET))
        self.assertFalse(verify_checkout(10, 20, token, "another-secret-0123456789abcdef"))
        self.assertFalse(verify_checkout(10, 20, None, SECRET))
        self.assertFalse(verify_checkout(10, 20, "forged", SECRET))


class JwtSecretValidationTest(unittest.TestCase):
    def _settings(self, secret: str) -> Settings:
        return Settings(
            _env_file=None,
            openai_api_key="k",
            telegram_bot_token="t",
            database_url="postgresql+psycopg://u:p@localhost/db",
            jwt_secret_key=secret,
        )

    def test_rejects_the_documented_placeholder_and_short_values(self) -> None:
        for bad in (
            "",
            "change-this-to-a-long-random-string",
            "dev-secret-change-me",
            "x" * 40,
            "a" * 31 + "b",
        ):
            with self.subTest(secret=bad):
                with self.assertRaises(ValidationError):
                    self._settings(bad)

    def test_accepts_a_random_looking_secret(self) -> None:
        value = self._settings("k9Qm2Zr7Tx4Vb8Nc1Ld6Pf3Hs5Jw0Ye2").jwt_secret_key
        self.assertEqual(value, "k9Qm2Zr7Tx4Vb8Nc1Ld6Pf3Hs5Jw0Ye2")


if __name__ == "__main__":
    unittest.main()
