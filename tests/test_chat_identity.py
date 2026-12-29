import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy.exc import IntegrityError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.core.chat import ChatService  # noqa: E402
from app.db.models import ChannelIdentity, ChannelType, EndUser  # noqa: E402


class FakeSession:
    def __init__(self, existing: ChannelIdentity | None = None) -> None:
        self.existing = existing
        self.added: list = []
        self._next_id = 100

    def scalar(self, _statement):
        return self.existing

    def add(self, obj) -> None:
        self._next_id += 1
        obj.id = self._next_id
        self.added.append(obj)

    def flush(self) -> None:
        pass

    def begin_nested(self):
        return nullcontext()


class RacingSession(FakeSession):
    """First lookup sees nothing, then another worker commits the identity before our insert."""

    def __init__(self, winner: ChannelIdentity) -> None:
        super().__init__()
        self.winner = winner
        self.lookups = 0

    def scalar(self, _statement):
        self.lookups += 1
        return None if self.lookups == 1 else self.winner

    def flush(self) -> None:
        if len(self.added) >= 2:
            raise IntegrityError("insert", {}, Exception("duplicate key"))


class GetOrCreateIdentityTest(unittest.TestCase):
    def test_creates_end_user_and_identity(self) -> None:
        session = FakeSession()
        shop = SimpleNamespace(id=3)

        identity = ChatService.get_or_create_identity(
            session, shop, ChannelType.telegram, 42, display_name="علی"
        )

        self.assertIsInstance(session.added[0], EndUser)
        self.assertEqual(session.added[0].display_name, "علی")
        self.assertIsInstance(session.added[1], ChannelIdentity)
        self.assertEqual(identity.shop_id, 3)
        self.assertEqual(identity.end_user_id, session.added[0].id)
        self.assertEqual(identity.channel, ChannelType.telegram)
        self.assertEqual(identity.external_id, "42")

    def test_reuses_existing_identity_without_writing(self) -> None:
        existing = SimpleNamespace(id=9)
        session = FakeSession(existing=existing)

        identity = ChatService.get_or_create_identity(
            session, SimpleNamespace(id=3), ChannelType.web, "visitor-1"
        )

        self.assertIs(identity, existing)
        self.assertEqual(session.added, [])

    def test_concurrent_insert_returns_the_winner_instead_of_raising(self) -> None:
        winner = SimpleNamespace(id=77)
        session = RacingSession(winner)

        identity = ChatService.get_or_create_identity(
            session, SimpleNamespace(id=3), ChannelType.web, "visitor-1"
        )

        self.assertIs(identity, winner)
        self.assertEqual(session.lookups, 2)


if __name__ == "__main__":
    unittest.main()
