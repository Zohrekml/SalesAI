import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.bot import handlers  # noqa: E402
from app.core.quota import MonthUsage  # noqa: E402
from app.db.models import ConversationMode  # noqa: E402


class FakeSession:
    def __init__(self, shop=None, conversations=None, conversation_by_id=None) -> None:
        self.shop = shop
        self.conversations = conversations or []
        self.conversation_by_id = conversation_by_id or {}
        self.added: list = []
        self.commits = 0
        self.close = Mock()

    def get(self, model, ident):
        if model.__name__ == "Shop":
            return self.shop
        return self.conversation_by_id.get(ident)

    def scalars(self, _statement):
        return SimpleNamespace(all=lambda: list(self.conversations))

    def add(self, obj) -> None:
        self.added.append(obj)

    def commit(self) -> None:
        self.commits += 1


def _update(user_id: int = 555, text: str = "سلام"):
    reply_text = AsyncMock()
    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=user_id),
        message=SimpleNamespace(text=text, reply_text=reply_text),
    )
    return update, reply_text


class BotCommandTest(unittest.IsolatedAsyncioTestCase):
    async def test_newchat_without_an_active_conversation_asks_for_start_link(self) -> None:
        session = FakeSession()
        update, reply_text = _update()

        with (
            patch("app.bot.handlers.SessionLocal", return_value=session),
            patch("app.bot.handlers.ChatService.find_active", return_value=None),
        ):
            await handlers.newchat_handler(update, SimpleNamespace())

        reply_text.assert_awaited_once_with(handlers.NEED_START_TEXT)
        session.close.assert_called_once_with()

    async def test_newchat_starts_a_fresh_conversation(self) -> None:
        shop = SimpleNamespace(id=3)
        identity = SimpleNamespace(id=5, active_conversation_id=7)
        conversation = SimpleNamespace(id=7, shop_id=3)
        session = FakeSession(shop=shop)
        update, reply_text = _update()

        with (
            patch("app.bot.handlers.SessionLocal", return_value=session),
            patch(
                "app.bot.handlers.ChatService.find_active",
                return_value=(identity, conversation),
            ),
            patch(
                "app.bot.handlers.ChatService.start",
                return_value=SimpleNamespace(text="خوش آمدید", conversation_id=9),
            ) as start,
        ):
            await handlers.newchat_handler(update, SimpleNamespace())

        start.assert_called_once_with(session, identity, shop, None)
        self.assertIn("خوش آمدید", reply_text.await_args.args[0])

    async def test_usage_reports_plan_quota_and_cost(self) -> None:
        shop = SimpleNamespace(id=3, plan="free")
        conversation = SimpleNamespace(id=7, shop_id=3)
        session = FakeSession(shop=shop)
        update, reply_text = _update()

        with (
            patch("app.bot.handlers.SessionLocal", return_value=session),
            patch(
                "app.bot.handlers.ChatService.find_active",
                return_value=(SimpleNamespace(id=5), conversation),
            ),
            patch("app.bot.handlers.Admission.daily_turns", return_value=3),
            patch(
                "app.bot.handlers.Admission.month_usage",
                return_value=MonthUsage(
                    turns=40, prompt_tokens=1, completion_tokens=1, cost_toman=1250.4
                ),
            ),
        ):
            await handlers.usage_handler(update, SimpleNamespace())

        text = reply_text.await_args.args[0]
        self.assertIn("امروز: 3 از 50 گفتگو", text)
        self.assertIn("این ماه: 40 از 500 گفتگو", text)
        self.assertIn("460", text)  # remaining this month
        self.assertIn("1,250 تومان", text)

    async def test_history_lists_conversations_with_resume_buttons(self) -> None:
        identity = SimpleNamespace(id=5, active_conversation_id=None)
        conversations = [
            SimpleNamespace(
                id=11, mode=ConversationMode.consultation, created_at=datetime(2026, 12, 29, 10, 30)
            ),
            SimpleNamespace(
                id=12, mode=ConversationMode.sales, created_at=datetime(2026, 12, 28, 9, 0)
            ),
        ]
        session = FakeSession(conversations=conversations)
        update, reply_text = _update()

        with (
            patch("app.bot.handlers.SessionLocal", return_value=session),
            patch(
                "app.bot.handlers.ChatService.find_active",
                return_value=(identity, SimpleNamespace(id=11)),
            ),
        ):
            await handlers.history_handler(update, SimpleNamespace())

        markup = reply_text.await_args.kwargs["reply_markup"]
        rows = markup.inline_keyboard
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0].callback_data, "nav:resume:11")
        self.assertIn("مشاوره", rows[0][0].text)
        self.assertEqual(rows[1][0].callback_data, "nav:resume:12")
        self.assertIn("فروش", rows[1][0].text)

    async def test_resume_callback_activates_the_owned_conversation(self) -> None:
        identity = SimpleNamespace(id=5, active_conversation_id=None, channel="telegram")
        conversation = SimpleNamespace(id=11, channel_identity_id=5)
        session = FakeSession(conversation_by_id={11: conversation})
        query = SimpleNamespace(
            data="nav:resume:11",
            answer=AsyncMock(),
            edit_message_reply_markup=AsyncMock(),
            message=SimpleNamespace(reply_text=AsyncMock()),
        )
        update = SimpleNamespace(effective_user=SimpleNamespace(id=555), callback_query=query)

        with (
            patch("app.bot.handlers.SessionLocal", return_value=session),
            patch(
                "app.bot.handlers.ChatService.find_active",
                return_value=(identity, SimpleNamespace(id=11)),
            ),
        ):
            await handlers.nav_callback_handler(update, SimpleNamespace())

        self.assertEqual(identity.active_conversation_id, 11)
        self.assertEqual(session.commits, 1)
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_resume_callback_rejects_someone_elses_conversation(self) -> None:
        identity = SimpleNamespace(id=5, active_conversation_id=None, channel="telegram")
        conversation = SimpleNamespace(id=11, channel_identity_id=999)
        session = FakeSession(conversation_by_id={11: conversation})
        query = SimpleNamespace(
            data="nav:resume:11",
            answer=AsyncMock(),
            edit_message_reply_markup=AsyncMock(),
            message=SimpleNamespace(reply_text=AsyncMock()),
        )
        update = SimpleNamespace(effective_user=SimpleNamespace(id=555), callback_query=query)

        with (
            patch("app.bot.handlers.SessionLocal", return_value=session),
            patch(
                "app.bot.handlers.ChatService.find_active",
                return_value=(identity, SimpleNamespace(id=11)),
            ),
        ):
            await handlers.nav_callback_handler(update, SimpleNamespace())

        self.assertIsNone(identity.active_conversation_id)
        self.assertEqual(session.commits, 0)
        query.message.reply_text.assert_awaited_once_with("این گفتگو پیدا نشد.")


if __name__ == "__main__":
    unittest.main()
