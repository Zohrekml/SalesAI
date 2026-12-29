import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.core.plans import (  # noqa: E402
    PLANS,
    effective_plan,
    plan_from_row,
    plan_from_subscription,
    price_for_plan,
    subscription_window,
)


class PlanPriceTest(unittest.TestCase):
    def test_price_for_plan_applies_duration_discounts(self) -> None:
        standard = PLANS["standard"]
        self.assertEqual(price_for_plan(standard, 1), 990_000)
        self.assertEqual(price_for_plan(standard, 3), round(990_000 * 3 * 0.90))
        self.assertEqual(price_for_plan(standard, 12), round(990_000 * 12 * 0.75))
        self.assertEqual(price_for_plan(PLANS["free"], 12), 0)

        with self.assertRaises(ValueError):
            price_for_plan(standard, 2)

    def test_plan_from_row_and_subscription(self) -> None:
        row = SimpleNamespace(
            key="gold",
            name="طلایی",
            description="پلن تست",
            monthly_price_toman=5_000,
            discount_percent_3=5,
            discount_percent_12=20,
            monthly_turns=100,
            daily_turns=10,
            turns_per_minute=2,
            max_products=50,
            max_faqs=7,
            max_broadcasts_per_month=3,
        )
        plan = plan_from_row(row)
        self.assertEqual((plan.name, plan.label, plan.monthly_turns), ("gold", "طلایی", 100))
        self.assertEqual(plan.max_products, 50)
        self.assertEqual(price_for_plan(plan, 12), round(5_000 * 12 * 0.80))

        sub = SimpleNamespace(
            plan_key="gold",
            plan_name="طلایی",
            monthly_turns=100,
            daily_turns=10,
            turns_per_minute=2,
            max_products=50,
            max_faqs=7,
            max_broadcasts_per_month=3,
        )
        copied = plan_from_subscription(sub)
        self.assertEqual(
            (copied.name, copied.label, copied.monthly_turns, copied.max_faqs),
            ("gold", "طلایی", 100, 7),
        )

    def test_effective_plan_falls_back_without_a_database(self) -> None:
        self.assertEqual(effective_plan(object(), SimpleNamespace(id=1, plan="pro")).name, "pro")
        self.assertEqual(
            effective_plan(None, SimpleNamespace(id=1, plan="unknown")).name, "free"
        )

    def test_subscription_window_is_months_of_30_days(self) -> None:
        start, end = subscription_window(3, datetime(2026, 1, 1))
        self.assertEqual((end - start).days, 90)
        self.assertEqual(start, datetime(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
