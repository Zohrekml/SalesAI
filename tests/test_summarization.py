import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.config import settings  # noqa: E402
from app.db.models import MessageRole  # noqa: E402
from app.orchestrator import graph  # noqa: E402


class FakeScalarResult:
    def __init__(self, rows: list) -> None:
        self.rows = rows

    def all(self) -> list:
        return list(self.rows)


class FakeSession:
    def __init__(self, rows: list) -> None:
        self.rows = rows

    def scalars(self, _statement):
        return FakeScalarResult(self.rows)


def _row(index: int, role=MessageRole.user, content: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(id=index, role=role, content=content or f"پیام {index}")


class SummarizeIfNeededTest(unittest.TestCase):
    def test_does_nothing_at_or_below_threshold(self) -> None:
        rows = [_row(i) for i in range(1, 5)]
        with (
            patch.object(settings, "summary_trigger_messages", 4),
            patch.object(settings, "summary_keep_recent", 2),
            patch.object(graph, "complete") as complete,
        ):
            summary, until, unsummarized = graph.summarize_if_needed(
                FakeSession(rows), 1, "قبلی", 0
            )

        complete.assert_not_called()
        self.assertEqual(summary, "قبلی")
        self.assertEqual(until, 0)
        self.assertEqual([m.id for m in unsummarized], [1, 2, 3, 4])

    def test_summarizes_older_messages_and_keeps_recent_window(self) -> None:
        rows = [
            _row(i, MessageRole.user if i % 2 else MessageRole.assistant) for i in range(1, 6)
        ]
        with (
            patch.object(settings, "summary_trigger_messages", 4),
            patch.object(settings, "summary_keep_recent", 2),
            patch.object(graph, "complete", return_value=" خلاصهٔ جدید ") as complete,
        ):
            summary, until, unsummarized = graph.summarize_if_needed(
                FakeSession(rows), 1, "خلاصهٔ قبلی", 0
            )

        complete.assert_called_once()
        args, kwargs = complete.call_args
        system_prompt, history, transcript = args
        self.assertIn("خلاصهٔ قبلی", system_prompt)
        self.assertEqual(history, [])
        self.assertIn("مشتری: پیام 1", transcript)
        self.assertIn("فروشنده: پیام 2", transcript)
        self.assertNotIn("پیام 4", transcript)
        self.assertNotIn("پیام 5", transcript)
        self.assertEqual(kwargs.get("temperature"), 0.2)
        self.assertEqual(kwargs.get("max_tokens"), settings.summary_max_tokens)
        self.assertEqual(summary, "خلاصهٔ جدید")
        self.assertEqual(until, 3)
        self.assertEqual([m.id for m in unsummarized], [4, 5])

    def test_respects_previous_cursor(self) -> None:
        rows = [_row(i) for i in range(1, 12)]
        with (
            patch.object(settings, "summary_trigger_messages", 4),
            patch.object(settings, "summary_keep_recent", 2),
            patch.object(graph, "complete") as complete,
        ):
            summary, until, unsummarized = graph.summarize_if_needed(
                FakeSession(rows), 1, "s", 8
            )

        complete.assert_not_called()
        self.assertEqual(summary, "s")
        self.assertEqual(until, 8)
        self.assertEqual([m.id for m in unsummarized], [9, 10, 11])

    def test_failed_summary_call_keeps_previous_state(self) -> None:
        rows = [_row(i) for i in range(1, 6)]
        with (
            patch.object(settings, "summary_trigger_messages", 4),
            patch.object(settings, "summary_keep_recent", 2),
            patch.object(graph, "complete", side_effect=RuntimeError("llm down")),
        ):
            summary, until, unsummarized = graph.summarize_if_needed(
                FakeSession(rows), 1, "قبلی", 0
            )

        self.assertEqual(summary, "قبلی")
        self.assertEqual(until, 0)
        self.assertEqual([m.id for m in unsummarized], [1, 2, 3, 4, 5])

    def test_empty_summary_keeps_previous_state(self) -> None:
        rows = [_row(i) for i in range(1, 6)]
        with (
            patch.object(settings, "summary_trigger_messages", 4),
            patch.object(settings, "summary_keep_recent", 2),
            patch.object(graph, "complete", return_value="   "),
        ):
            summary, until, unsummarized = graph.summarize_if_needed(
                FakeSession(rows), 1, "قبلی", 0
            )

        self.assertEqual(summary, "قبلی")
        self.assertEqual(until, 0)
        self.assertEqual(len(unsummarized), 5)


if __name__ == "__main__":
    unittest.main()
