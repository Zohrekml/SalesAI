import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.bot.handlers import text_handler  # noqa: E402


class FakeSession:
    def __init__(self, shop) -> None:
        self.shop = shop
        self.close = Mock()

    def get(self, *_args):
        return self.shop


class TelegramErrorTest(unittest.IsolatedAsyncioTestCase):
    async def test_unexpected_turn_failure_replies_to_user(self) -> None:
        shop = SimpleNamespace(id=3)
        conversation = SimpleNamespace(id=7, shop_id=3)
        session = FakeSession(shop)
        reply_text = AsyncMock()
        update = SimpleNamespace(
            effective_user=SimpleNamespace(id=999),
            message=SimpleNamespace(text="سلام", reply_text=reply_text),
        )

        with (
            patch("app.bot.handlers.SessionLocal", return_value=session),
            patch(
                "app.bot.handlers.ChatService.find_active",
                return_value=(SimpleNamespace(id=1), conversation),
            ),
            patch("app.bot.handlers.ChatService.send", side_effect=RuntimeError("down")),
            patch("app.bot.handlers.logger.exception") as log_error,
        ):
            await text_handler(update, SimpleNamespace())

        reply_text.assert_awaited_once_with(
            "سرویس پاسخ‌گویی موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید."
        )
        log_error.assert_called_once_with("telegram turn failed for shop %s", 3)
        session.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
