import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.core.chat import ChatService, TurnResult  # noqa: E402


class FakeSession:
    def __init__(self) -> None:
        self.added: list = []
        self.commits = 0

    def get(self, *_args):
        return None

    def add(self, obj) -> None:
        self.added.append(obj)

    def commit(self) -> None:
        self.commits += 1


def _reservation() -> SimpleNamespace:
    return SimpleNamespace(
        id=1, model=None, prompt_tokens=0, completion_tokens=0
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
            patch("app.core.chat.Admission.reserve_turn", return_value=_reservation()) as reserve,
            patch("app.core.chat.run_turn", return_value="پاسخ فروشنده") as run,
        ):
            result = ChatService.send(session, conversation, shop, "سلام")

        reserve.assert_called_once_with(session, shop, 7, None)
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
            patch("app.core.chat.Admission.reserve_turn", return_value=_reservation()),
            patch("app.core.chat.run_turn", return_value="ok"),
        ):
            result = ChatService.send(FakeSession(), conversation, SimpleNamespace(id=3), "سلام")

        self.assertEqual(result.mode, "explore")
        self.assertEqual(result.stage, "browsing")
        self.assertEqual(result.suggested_product_ids, [])

    def test_send_releases_reservation_when_the_turn_fails(self) -> None:
        conversation = SimpleNamespace(id=7, state={})
        reservation = _reservation()
        session = FakeSession()

        with (
            patch("app.core.chat.Admission.reserve_turn", return_value=reservation),
            patch("app.core.chat.run_turn", side_effect=RuntimeError("llm down")),
            patch("app.core.chat.Admission.release_turn") as release,
        ):
            with self.assertRaises(RuntimeError):
                ChatService.send(session, conversation, SimpleNamespace(id=3), "سلام")

        release.assert_called_once_with(session, reservation)
        self.assertEqual(session.commits, 0)


if __name__ == "__main__":
    unittest.main()
