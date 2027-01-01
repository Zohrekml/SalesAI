import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.bot.bale import (  # noqa: E402
    BaleAPI,
    BaleAPIError,
    BaleBotProxy,
    BaleBotRunner,
    BaleUpdate,
)
from app.bot.handlers import current_channel  # noqa: E402
from app.db.models import ChannelType  # noqa: E402


def _mock_api(responses=None):
    calls: list[dict] = []
    queue = list(responses or [])

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else None
        calls.append(
            {
                "method": request.url.path.rsplit("/", 1)[-1],
                "path": request.url.path,
                "host": request.url.host,
                "body": body,
            }
        )
        if queue:
            return queue.pop(0)
        return httpx.Response(200, json={"ok": True, "result": {"message_id": len(calls)}})

    api = BaleAPI(
        "123456:secret",
        base_url="https://tapi.bale.ai/bot",
        transport=httpx.MockTransport(handler),
    )
    return api, calls


class BaleAPITest(unittest.IsolatedAsyncioTestCase):
    async def test_requests_use_bale_base_url_and_bot_token(self) -> None:
        api, calls = _mock_api(
            [
                httpx.Response(
                    200, json={"ok": True, "result": {"id": 1, "username": "shop_bot"}}
                )
            ]
        )
        try:
            me = await api.get_me()
        finally:
            await api.aclose()

        self.assertEqual(me["username"], "shop_bot")
        self.assertEqual(calls[0]["host"], "tapi.bale.ai")
        self.assertEqual(calls[0]["path"], "/bot123456:secret/getMe")
        self.assertEqual(calls[0]["method"], "getMe")

    async def test_send_message_serializes_keyboard_markup(self) -> None:
        api, calls = _mock_api()
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("دکمه", callback_data="cats")]])
        try:
            await api.send_message(chat_id=777, text="سلام", reply_markup=markup)
        finally:
            await api.aclose()

        self.assertEqual(calls[0]["method"], "sendMessage")
        self.assertEqual(
            calls[0]["body"],
            {
                "chat_id": 777,
                "text": "سلام",
                "reply_markup": {
                    "inline_keyboard": [[{"text": "دکمه", "callback_data": "cats"}]]
                },
            },
        )

    async def test_send_photo_edit_markup_and_answer_callback(self) -> None:
        api, calls = _mock_api()
        try:
            await api.send_photo(chat_id=777, photo="https://example.com/a.jpg", caption="عکس")
            await api.edit_message_reply_markup(chat_id=777, message_id=9, reply_markup=None)
            await api.answer_callback_query("cbq-1", None)
        finally:
            await api.aclose()

        self.assertEqual(
            calls[0]["body"],
            {"chat_id": 777, "photo": "https://example.com/a.jpg", "caption": "عکس"},
        )
        self.assertEqual(
            calls[1]["body"],
            {
                "chat_id": 777,
                "message_id": 9,
                "reply_markup": {"inline_keyboard": []},
            },
        )
        self.assertEqual(calls[2]["body"], {"callback_query_id": "cbq-1"})

    async def test_reply_keyboard_markup_is_converted_to_dict(self) -> None:
        markup = ReplyKeyboardMarkup(
            [[KeyboardButton("گزینه")]], resize_keyboard=True, one_time_keyboard=True
        )
        payload = json.loads(json.dumps(markup.to_dict()))
        self.assertEqual(payload["keyboard"], [[{"text": "گزینه"}]])
        self.assertTrue(payload["resize_keyboard"])

    async def test_api_error_raises_with_description_and_code(self) -> None:
        api, _ = _mock_api(
            [
                httpx.Response(
                    200,
                    json={
                        "ok": False,
                        "error_code": 403,
                        "description": "Forbidden: bot was blocked by the user",
                    },
                )
            ]
        )
        try:
            with self.assertRaises(BaleAPIError) as ctx:
                await api.send_message(chat_id=1, text="سلام")
        finally:
            await api.aclose()

        self.assertEqual(ctx.exception.error_code, 403)
        self.assertIn("blocked", str(ctx.exception))
        self.assertEqual(ctx.exception.method, "sendMessage")

    async def test_update_shims_parse_bale_payloads_and_reply(self) -> None:
        api, calls = _mock_api()
        proxy = BaleBotProxy(api)
        update = BaleUpdate(
            {
                "update_id": 5,
                "message": {
                    "message_id": 11,
                    "from": {"id": 777, "first_name": "مشتری", "last_name": "بله"},
                    "chat": {"id": 777, "type": "private"},
                    "text": "/start bale123456",
                },
            },
            proxy,
        )
        try:
            self.assertEqual(update.effective_user.id, 777)
            self.assertEqual(update.effective_user.full_name, "مشتری بله")
            self.assertEqual(update.effective_chat.id, 777)
            self.assertEqual(update.message.text, "/start bale123456")
            await update.message.reply_text("سلام")
            await update.message.reply_photo("https://example.com/p.jpg", caption="محصول")
        finally:
            await api.aclose()

        self.assertEqual(
            calls[0]["body"], {"chat_id": 777, "text": "سلام"}
        )
        self.assertEqual(
            calls[1]["body"],
            {
                "chat_id": 777,
                "photo": "https://example.com/p.jpg",
                "caption": "محصول",
            },
        )

    async def test_callback_query_shim_answers_and_removes_markup(self) -> None:
        api, calls = _mock_api()
        proxy = BaleBotProxy(api)
        update = BaleUpdate(
            {
                "update_id": 6,
                "callback_query": {
                    "id": "cbq-1",
                    "from": {"id": 777, "first_name": "مشتری"},
                    "message": {"message_id": 12, "chat": {"id": 777, "type": "private"}},
                    "data": "nav:resume:3",
                },
            },
            proxy,
        )
        query = update.callback_query
        self.assertEqual(query.data, "nav:resume:3")
        self.assertEqual(update.effective_user.id, 777)
        self.assertEqual(query.message.chat.id, 777)
        try:
            await query.answer()
            await query.edit_message_reply_markup(reply_markup=None)
        finally:
            await api.aclose()

        self.assertEqual(calls[0]["body"], {"callback_query_id": "cbq-1"})
        self.assertEqual(
            calls[1]["body"],
            {"chat_id": 777, "message_id": 12, "reply_markup": {"inline_keyboard": []}},
        )


class _FakeRunnerAPI:
    def __init__(self) -> None:
        self.answers: list[tuple[str, str | None]] = []

    async def answer_callback_query(self, callback_query_id: str, text: str | None = None) -> bool:
        self.answers.append((callback_query_id, text))
        return True


def _message_update(text: str) -> dict:
    return {
        "update_id": 1,
        "message": {
            "message_id": 10,
            "from": {"id": 777, "first_name": "مشتری"},
            "chat": {"id": 777, "type": "private"},
            "text": text,
        },
    }


class BaleRunnerDispatchTest(unittest.IsolatedAsyncioTestCase):
    async def test_commands_text_and_callbacks_are_dispatched(self) -> None:
        api = _FakeRunnerAPI()
        runner = BaleBotRunner(api)
        start = AsyncMock()
        text = AsyncMock()
        nav = AsyncMock()
        catalog = AsyncMock()
        with (
            patch("app.bot.bale.start_handler", start),
            patch("app.bot.bale.text_handler", text),
            patch("app.bot.bale.nav_callback_handler", nav),
            patch("app.bot.bale.catalog_callback_handler", catalog),
        ):
            await runner.handle_update(_message_update("/start bale123456"))
            self.assertEqual(start.await_args.args[1].args, ["bale123456"])
            self.assertEqual(start.await_args.args[0].effective_user.id, 777)
            self.assertEqual(current_channel(), ChannelType.bale)

            await runner.handle_update(_message_update("سلام"))
            self.assertEqual(text.await_count, 1)

            await runner.handle_update(_message_update("/unknown something"))
            self.assertEqual(start.await_count, 1)
            self.assertEqual(text.await_count, 1)

            await runner.handle_update(
                {"update_id": 2, "callback_query": {"id": "q-cat", "from": {"id": 777}, "data": "cats"}}
            )
            self.assertEqual(catalog.await_count, 1)

            await runner.handle_update(
                {"update_id": 3, "callback_query": {"id": "q-nav", "from": {"id": 777}, "data": "nav:resume:9"}}
            )
            self.assertEqual(nav.await_count, 1)

            await runner.handle_update(
                {"update_id": 4, "callback_query": {"id": "q-other", "from": {"id": 777}, "data": "zzz"}}
            )
            self.assertEqual(api.answers, [("q-other", None)])


class BaleRunnerConfigTest(unittest.IsolatedAsyncioTestCase):
    async def test_run_bale_bot_requires_a_token(self) -> None:
        from app.bot.bale import run_bale_bot
        from app.config import settings

        with patch.object(settings, "bale_bot_token", ""):
            with self.assertRaises(RuntimeError):
                await run_bale_bot()


if __name__ == "__main__":
    unittest.main()
