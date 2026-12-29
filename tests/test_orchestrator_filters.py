import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.orchestrator import nodes  # noqa: E402


class _Result:
    def __init__(self, rows: list) -> None:
        self._rows = rows

    def all(self) -> list:
        return list(self._rows)


class FakeSession:
    def __init__(self, results: list | None = None) -> None:
        self.results = list(results or [])
        self.added: list = []

    def scalars(self, _statement):
        return _Result(self.results.pop(0) if self.results else [])

    def add(self, obj) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        pass


def _config(session: FakeSession, shop_id: int = 3, conversation_id: int = 7) -> dict:
    return {
        "configurable": {
            "session": session,
            "shop": SimpleNamespace(id=shop_id),
            "conversation": SimpleNamespace(id=conversation_id),
        }
    }


def _intent_json(intent: str = "needs_clarification", mode: str = "explore", stage: str = "browsing") -> str:
    return json.dumps(
        {
            "intent": intent,
            "mode": mode,
            "stage": stage,
            "value_driver": None,
            "objection": None,
            "target_product_name": None,
        }
    )


def _state(user_text: str, **overrides) -> dict:
    state = {
        "mode": "explore",
        "product_id": None,
        "explore_filters": {},
        "last_suggested_product_ids": [],
        "stage": "browsing",
        "messages": [{"role": "user", "content": user_text}],
    }
    state.update(overrides)
    return state


class AnalyzeIntentConstraintTest(unittest.TestCase):
    def _run(self, user_text: str, categories: list[str], llm_intent: str = "needs_clarification"):
        # No recent products -> list_products_by_ids() returns early; the first query is
        # list_categories().
        session = FakeSession(results=[categories])
        with (
            patch("app.orchestrator.nodes.build_analyze_intent_prompt", return_value="intent-prompt"),
            patch("app.orchestrator.nodes.complete", return_value=_intent_json(llm_intent)),
        ):
            result = nodes.analyze_intent(_state(user_text), _config(session))
        return result

    def test_explicit_budget_overrides_needs_clarification(self) -> None:
        result = self._run("یه گوشی زیر ۱۰ میلیون می‌خوام", ["موبایل", "هدفون"])

        self.assertEqual(result["intent"], "browsing")
        self.assertEqual(result["mode"], "explore")
        self.assertEqual(result["explore_filters"], {"max_price": 10_000_000})

    def test_explicit_category_overrides_needs_clarification(self) -> None:
        result = self._run("یه هدفون بی‌سیم می‌خوام", ["هدفون", "موبایل"])

        self.assertEqual(result["intent"], "browsing")
        self.assertEqual(result["explore_filters"], {"category": "هدفون"})

    def test_existing_filters_are_kept_and_merged(self) -> None:
        session = FakeSession(results=[["هدفون", "موبایل"]])
        state = _state("زیر ۵ میلیون", explore_filters={"category": "هدفون"})
        with (
            patch("app.orchestrator.nodes.build_analyze_intent_prompt", return_value="intent-prompt"),
            patch("app.orchestrator.nodes.complete", return_value=_intent_json()),
        ):
            result = nodes.analyze_intent(state, _config(session))

        self.assertEqual(result["explore_filters"], {"category": "هدفون", "max_price": 5_000_000})

    def test_no_explicit_constraint_keeps_the_clarifying_question(self) -> None:
        result = self._run("سلام، چه خبر؟", ["موبایل", "هدفون"])

        self.assertEqual(result["intent"], "needs_clarification")
        self.assertEqual(result["explore_filters"], {})

    def test_explicit_constraint_does_not_override_other_intents(self) -> None:
        result = self._run("لپ تاپ گیمینگ ایسر Predator دارید؟", ["لپ‌تاپ"], llm_intent="other")

        self.assertEqual(result["intent"], "other")
        self.assertEqual(result["explore_filters"], {"category": "لپ‌تاپ"})


class FuseExploreFiltersTest(unittest.TestCase):
    def _products_context(self) -> list[dict]:
        return [
            {
                "type": "vector_products",
                "items": [
                    {"id": 1, "title": "سونی", "price": 21_000_000, "category": "هدفون"},
                    {"id": 2, "title": "انکر", "price": 4_200_000, "category": "هدفون"},
                    {"id": 4, "title": "ردمی", "price": 8_900_000, "category": "موبایل"},
                ],
            },
            {
                "type": "sql_products",
                "items": [
                    {"id": 3, "title": "ایرفادز", "price": 1_800_000, "category": "هندزفری"},
                    {"id": 2, "title": "انکر", "price": 4_200_000, "category": "هدفون"},
                ],
            },
        ]

    def _fuse(self, filters: dict, value_driver: str | None = None):
        session = FakeSession()
        state = {
            "explore_filters": filters,
            "value_driver": value_driver,
            "retrieved_context": self._products_context(),
        }
        result = nodes.fuse_results_explore(state, _config(session))
        return result, session

    def test_max_price_drops_out_of_budget_products_from_the_merged_results(self) -> None:
        result, session = self._fuse({"max_price": 5_000_000})

        self.assertEqual(result["last_suggested_product_ids"], [2, 3])
        self.assertEqual(len(session.added), 2)  # one product_view event per shown product

    def test_category_filter_is_applied_to_the_merged_results(self) -> None:
        result, _ = self._fuse({"category": "هدفون"})

        self.assertEqual(sorted(result["last_suggested_product_ids"]), [1, 2])

    def test_combined_filters_and_low_price_sorting(self) -> None:
        result, _ = self._fuse({"category": "هدفون", "max_price": 5_000_000}, value_driver="low_price")

        self.assertEqual(result["last_suggested_product_ids"], [2])

    def test_without_filters_all_unique_products_are_kept(self) -> None:
        result, _ = self._fuse({})

        self.assertEqual(sorted(result["last_suggested_product_ids"]), [1, 2, 3, 4])


if __name__ == "__main__":
    unittest.main()
