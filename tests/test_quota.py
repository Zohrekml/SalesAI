import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.ai.usage import meter, record_usage  # noqa: E402
from app.config import settings  # noqa: E402
from app.core.plans import plan_for  # noqa: E402
from app.core.quota import TURN_KIND, Admission, MonthUsage, QuotaExceeded  # noqa: E402
from app.db.models import ChannelType, UsageRecord  # noqa: E402


class FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    def incr(self, key: str) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    def ttl(self, key: str) -> int:
        return self.ttls.get(key, -1)

    def expire(self, key: str, seconds: int) -> bool:
        self.ttls[key] = seconds
        return True


class FakeDb:
    def __init__(self) -> None:
        self.added: list = []
        self.deleted: list = []
        self.commits = 0
        self.rolled_back = 0

    def get_bind(self):
        return None

    def add(self, obj) -> None:
        self.added.append(obj)

    def delete(self, obj) -> None:
        self.deleted.append(obj)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rolled_back += 1


class PlanTest(unittest.TestCase):
    def test_unknown_plan_falls_back_to_free(self) -> None:
        self.assertEqual(plan_for(SimpleNamespace(plan="gold")).name, "free")

    def test_missing_plan_uses_default(self) -> None:
        self.assertEqual(plan_for(SimpleNamespace()).name, "free")

    def test_known_plan_is_returned(self) -> None:
        self.assertEqual(plan_for(SimpleNamespace(plan="pro")).name, "pro")


class MeterTest(unittest.TestCase):
    def test_sums_calls_within_scope(self) -> None:
        with meter() as usage:
            record_usage("gpt-4o-mini", SimpleNamespace(prompt_tokens=10, completion_tokens=4))
            record_usage("gpt-4o-mini", SimpleNamespace(prompt_tokens=2, completion_tokens=1))

        self.assertEqual(usage.calls, 2)
        self.assertEqual(usage.prompt_tokens, 12)
        self.assertEqual(usage.completion_tokens, 5)
        self.assertEqual(usage.model, "gpt-4o-mini")

    def test_recording_outside_meter_is_a_noop(self) -> None:
        record_usage("gpt", SimpleNamespace(prompt_tokens=5, completion_tokens=5))

        with meter() as usage:
            self.assertEqual(usage.calls, 0)
            self.assertEqual(usage.prompt_tokens, 0)
            self.assertEqual(usage.completion_tokens, 0)

    def test_meter_resets_after_an_exception(self) -> None:
        with self.assertRaises(RuntimeError):
            with meter() as usage:
                record_usage("gpt", SimpleNamespace(prompt_tokens=3, completion_tokens=1))
                raise RuntimeError("boom")

        self.assertEqual(usage.calls, 1)
        with meter() as fresh:
            self.assertEqual(fresh.calls, 0)


class AdmissionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.shop = SimpleNamespace(id=7, plan="free")
        self.identity = SimpleNamespace(id=11)
        self.redis = FakeRedis()
        self.zero_month = MonthUsage(turns=0, prompt_tokens=0, completion_tokens=0)
        self._patches = [
            patch("app.core.quota.get_redis_client", return_value=self.redis),
            patch.object(Admission, "daily_turns", return_value=0),
            patch.object(Admission, "month_usage", return_value=self.zero_month),
        ]
        for item in self._patches:
            item.start()

    def tearDown(self) -> None:
        for item in self._patches:
            item.stop()

    def test_allows_turns_within_rate_limit(self) -> None:
        for _ in range(8):
            Admission.check(object(), self.shop, self.identity)

    def test_blocks_burst_over_rate_limit(self) -> None:
        for _ in range(8):
            Admission.check(object(), self.shop, self.identity)

        with self.assertRaises(QuotaExceeded) as ctx:
            Admission.check(object(), self.shop, self.identity)

        self.assertEqual(ctx.exception.retry_after, 60)

    def test_rate_limit_is_shared_across_identities_of_the_same_shop(self) -> None:
        for _ in range(8):
            Admission.check(object(), self.shop, self.identity)

        # A different visitor of the same shop shares the shop's per-minute budget...
        with self.assertRaises(QuotaExceeded):
            Admission.check(object(), self.shop, SimpleNamespace(id=12))
        # ...while another shop has its own counter.
        Admission.check(object(), SimpleNamespace(id=8, plan="free"), SimpleNamespace(id=12))

    def test_blocks_when_daily_quota_reached(self) -> None:
        with patch.object(Admission, "daily_turns", return_value=50):
            with self.assertRaises(QuotaExceeded) as ctx:
                Admission.check(object(), self.shop, self.identity)

        self.assertIn("امروز", ctx.exception.detail)

    def test_blocks_when_monthly_quota_reached(self) -> None:
        with patch.object(
            Admission,
            "month_usage",
            return_value=MonthUsage(turns=500, prompt_tokens=0, completion_tokens=0),
        ):
            with self.assertRaises(QuotaExceeded) as ctx:
                Admission.check(object(), self.shop, self.identity)

        self.assertIn("ماهانه", ctx.exception.detail)

    def test_redis_outage_fails_open(self) -> None:
        with patch("app.core.quota.get_redis_client", side_effect=RuntimeError("down")):
            Admission.check(object(), self.shop, self.identity)

    def test_month_usage_totals_tokens(self) -> None:
        usage = MonthUsage(turns=3, prompt_tokens=100, completion_tokens=40)
        self.assertEqual(usage.total_tokens, 140)
        self.assertEqual(usage.cost_toman, 0.0)

    def test_check_without_rate_enforcement_skips_the_redis_counter(self) -> None:
        for _ in range(8):
            Admission.check(object(), self.shop, self.identity)

        with self.assertRaises(QuotaExceeded):
            Admission.check(object(), self.shop, self.identity)
        # The owner's playground still checks quota, but does not spend the shop's rate budget.
        Admission.check(object(), self.shop, self.identity, enforce_rate=False)
        self.assertEqual(self.redis.counts[f"rate:{self.shop.id}"], 9)


class FakeScalarDb:
    def __init__(self, values: list) -> None:
        self.values = list(values)

    def scalar(self, _statement):
        return self.values.pop(0) if self.values else 0


class ConversationSpentTest(unittest.TestCase):
    def test_spent_when_turn_count_reaches_limit(self) -> None:
        with (
            patch.object(settings, "max_turns_per_conversation", 3),
            patch.object(settings, "max_cost_per_conversation_toman", 1000.0),
        ):
            self.assertTrue(Admission.conversation_spent(FakeScalarDb([3]), 5))
            self.assertFalse(Admission.conversation_spent(FakeScalarDb([2, 999.99]), 5))

    def test_spent_when_cost_reaches_limit(self) -> None:
        with (
            patch.object(settings, "max_turns_per_conversation", 20),
            patch.object(settings, "max_cost_per_conversation_toman", 3000.0),
        ):
            self.assertTrue(Admission.conversation_spent(FakeScalarDb([1, 3000.0]), 5))
            self.assertFalse(Admission.conversation_spent(FakeScalarDb([1, 2999.99]), 5))


class ReserveTurnTest(unittest.TestCase):
    def setUp(self) -> None:
        self.shop = SimpleNamespace(id=7, plan="free")
        self.redis = FakeRedis()
        self.zero_month = MonthUsage(turns=0, prompt_tokens=0, completion_tokens=0)
        self._patches = [
            patch("app.core.quota.get_redis_client", return_value=self.redis),
            patch.object(Admission, "daily_turns", return_value=0),
            patch.object(Admission, "month_usage", return_value=self.zero_month),
        ]
        for item in self._patches:
            item.start()

    def tearDown(self) -> None:
        for item in self._patches:
            item.stop()

    def test_reserve_turn_inserts_placeholder_and_commits(self) -> None:
        db = FakeDb()

        record = Admission.reserve_turn(db, self.shop, conversation_id=5, channel=ChannelType.web)

        self.assertIsInstance(record, UsageRecord)
        self.assertEqual(record.shop_id, 7)
        self.assertEqual(record.conversation_id, 5)
        self.assertEqual(record.channel, ChannelType.web)
        self.assertEqual(record.kind, TURN_KIND)
        self.assertEqual(record.prompt_tokens, 0)
        self.assertEqual(record.completion_tokens, 0)
        self.assertIn(record, db.added)
        self.assertEqual(db.commits, 1)

    def test_reserve_turn_does_not_insert_when_quota_is_exhausted(self) -> None:
        db = FakeDb()
        with patch.object(Admission, "daily_turns", return_value=50):
            with self.assertRaises(QuotaExceeded):
                Admission.reserve_turn(db, self.shop, conversation_id=5, channel=None)

        self.assertEqual(db.added, [])
        self.assertEqual(db.commits, 0)

    def test_release_turn_deletes_the_reservation(self) -> None:
        db = FakeDb()
        record = UsageRecord(shop_id=7, kind=TURN_KIND)

        Admission.release_turn(db, record)

        self.assertEqual(db.deleted, [record])
        self.assertGreaterEqual(db.rolled_back, 1)
        self.assertEqual(db.commits, 1)

    def test_release_turn_ignores_none(self) -> None:
        db = FakeDb()
        Admission.release_turn(db, None)
        self.assertEqual(db.commits, 0)

    def test_reserve_turn_skip_rate_leaves_rate_budget_untouched(self) -> None:
        key = f"rate:{self.shop.id}"
        self.redis.counts[key] = 8  # already at the free plan's per-minute cap

        with self.assertRaises(QuotaExceeded):
            Admission.reserve_turn(FakeDb(), self.shop, conversation_id=5, channel=None)
        self.assertEqual(self.redis.counts[key], 9)

        db = FakeDb()
        record = Admission.reserve_turn(
            db, self.shop, conversation_id=5, channel=None, skip_rate=True
        )
        self.assertEqual(self.redis.counts[key], 9)
        self.assertIn(record, db.added)


if __name__ == "__main__":
    unittest.main()
