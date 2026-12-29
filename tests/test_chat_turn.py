import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.ai.usage import record_usage  # noqa: E402
from app.core.chat import ChatService, TurnResult  # noqa: E402
from app.db.models import ChannelType, ConversationMode  # noqa: E402


class FakeSession:
    def __init__(self, identities: dict | None = None) -> None:
        self.identities = identities or {}
        self.added: list = []
        self.commits = 0
        self._next_id = 100

    def get(self, model, ident):
        return self.identities.get(ident)

    def add(self, obj) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                self._next_id += 1
                obj.id = self._next_id

    def commit(self) -> None:
        self.commits += 1


def _reservation() -> SimpleNamespace:
    return SimpleNamespace(
        id=1,
        model=None,
        prompt_tokens=0,
        completion_tokens=0,
        embedding_tokens=0,
        cost_toman=0,
    )


class SendTest(unittest.TestCase):
    def test_send_returns_channel_neutral_result(self) -> None:
        conversation = SimpleNamespace(
            id=7,
            state={
                "mode": "product",
                "stage": "considering",
                "last_suggested_product_ids": [4, 5],
            },
        )
        session = FakeSession()
        shop = SimpleNamespace(id=3)

        with (
            patch("app.core.chat.Admission.conversation_spent", return_value=False),
            patch("app.core.chat.Admission.reserve_turn", return_value=_reservation()) as reserve,
            patch("app.core.chat.run_turn", return_value="پاسخ فروشنده") as run,
        ):
            result = ChatService.send(session, conversation, shop, "سلام")

        reserve.assert_called_once_with(session, shop, 7, None, skip_rate=False)
        run.assert_called_once()
        self.assertEqual(session.commits, 1)
        self.assertIsInstance(result, TurnResult)
        self.assertEqual(result.text, "پاسخ فروشنده")
        self.assertEqual(result.conversation_id, 7)
        self.assertEqual(result.mode, "product")
        self.assertEqual(result.stage, "considering")
        self.assertEqual(result.suggested_product_ids, [4, 5])

    def test_send_defaults_when_state_is_empty(self) -> None:
        conversation = SimpleNamespace(id=8, state={})

        with (
            patch("app.core.chat.Admission.conversation_spent", return_value=False),
            patch("app.core.chat.Admission.reserve_turn", return_value=_reservation()),
            patch("app.core.chat.run_turn", return_value="ok"),
        ):
            result = ChatService.send(FakeSession(), conversation, SimpleNamespace(id=3), "سلام")

        self.assertEqual(result.mode, "explore")
        self.assertEqual(result.stage, "browsing")
        self.assertEqual(result.suggested_product_ids, [])

    def test_send_finalizes_tokens_and_toman_cost_on_the_reservation(self) -> None:
        conversation = SimpleNamespace(id=7, state={"mode": "explore"})
        reservation = _reservation()

        def fake_turn(*_args):
            record_usage("gpt-4o-mini", SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=1_000_000))
            return "پاسخ"

        with (
            patch("app.core.chat.Admission.conversation_spent", return_value=False),
            patch("app.core.chat.Admission.reserve_turn", return_value=reservation),
            patch("app.core.chat.run_turn", side_effect=fake_turn),
        ):
            result = ChatService.send(FakeSession(), conversation, SimpleNamespace(id=3), "سلام")

        self.assertEqual(reservation.prompt_tokens, 1_000_000)
        self.assertEqual(reservation.completion_tokens, 1_000_000)
        self.assertEqual(reservation.model, "gpt-4o-mini")
        # (1M * 0.15 + 1M * 0.60) / 1M * 300,000 = 225,000 toman with the default price table.
        self.assertEqual(float(reservation.cost_toman), 225_000.0)
        self.assertEqual(result.cost_toman, 225_000.0)
        self.assertEqual(result.prompt_tokens, 1_000_000)

    def test_send_releases_reservation_when_the_turn_fails(self) -> None:
        conversation = SimpleNamespace(id=7, state={})
        reservation = _reservation()
        session = FakeSession()

        with (
            patch("app.core.chat.Admission.conversation_spent", return_value=False),
            patch("app.core.chat.Admission.reserve_turn", return_value=reservation),
            patch("app.core.chat.run_turn", side_effect=RuntimeError("llm down")),
            patch("app.core.chat.Admission.release_turn") as release,
        ):
            with self.assertRaises(RuntimeError):
                ChatService.send(session, conversation, SimpleNamespace(id=3), "سلام")

        release.assert_called_once_with(session, reservation)
        self.assertEqual(session.commits, 0)

    def test_send_rolls_into_a_fresh_conversation_when_spent(self) -> None:
        identity = SimpleNamespace(
            id=5, active_conversation_id=7, channel=ChannelType.telegram
        )
        session = FakeSession(identities={5: identity})
        conversation = SimpleNamespace(
            id=7,
            channel_identity_id=5,
            state={},
            mode=ConversationMode.sales,
            product_id=12,
            telegram_user_id=555,
        )
        shop = SimpleNamespace(id=3)
        reservation = _reservation()

        with (
            patch("app.core.chat.Admission.conversation_spent", return_value=True),
            patch("app.core.chat.RedisStateStore.set"),
            patch("app.core.chat.Admission.reserve_turn", return_value=reservation) as reserve,
            patch("app.core.chat.run_turn", return_value="پاسخ در گفتگوی جدید") as run,
        ):
            result = ChatService.send(session, conversation, shop, "سلام")

        new_conversation = run.call_args.args[1]
        self.assertNotEqual(new_conversation.id, 7)
        self.assertEqual(new_conversation.mode, ConversationMode.sales)
        self.assertEqual(new_conversation.product_id, 12)
        self.assertEqual(new_conversation.channel_identity_id, 5)
        self.assertEqual(identity.active_conversation_id, new_conversation.id)
        self.assertEqual(result.conversation_id, new_conversation.id)
        self.assertEqual(result.mode, "product")
        reserve.assert_called_once_with(
            session, shop, new_conversation.id, ChannelType.telegram, skip_rate=False
        )


if __name__ == "__main__":
    unittest.main()
