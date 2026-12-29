import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.ai import llm as llm_module  # noqa: E402
from app.ai.breaker import CircuitBreaker  # noqa: E402
from app.config import settings  # noqa: E402


class FakeClock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class CircuitBreakerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.breaker = CircuitBreaker(failure_threshold=2, reset_seconds=30, clock=self.clock)

    def test_opens_after_threshold_and_blocks_until_reset(self) -> None:
        self.assertTrue(self.breaker.allow("p"))
        self.breaker.record_failure("p")
        self.assertTrue(self.breaker.allow("p"))
        self.breaker.record_failure("p")

        self.assertFalse(self.breaker.allow("p"))
        self.assertTrue(self.breaker.is_open("p"))
        self.clock.advance(30)
        self.assertFalse(self.breaker.is_open("p"))

    def test_half_open_allows_a_single_trial_and_success_closes(self) -> None:
        self.breaker.record_failure("p")
        self.breaker.record_failure("p")
        self.clock.advance(31)

        self.assertTrue(self.breaker.allow("p"))  # the one trial
        self.assertFalse(self.breaker.allow("p"))  # trial still in flight
        self.breaker.record_success("p")
        self.assertTrue(self.breaker.allow("p"))
        self.assertTrue(self.breaker.allow("p"))

    def test_half_open_failure_reopens_for_a_full_window(self) -> None:
        self.breaker.record_failure("p")
        self.breaker.record_failure("p")
        self.clock.advance(31)
        self.assertTrue(self.breaker.allow("p"))
        self.breaker.record_failure("p")

        self.assertFalse(self.breaker.allow("p"))
        self.clock.advance(29)
        self.assertFalse(self.breaker.allow("p"))
        self.clock.advance(2)
        self.assertTrue(self.breaker.allow("p"))

    def test_release_frees_a_half_open_slot_without_a_verdict(self) -> None:
        self.breaker.record_failure("p")
        self.breaker.record_failure("p")
        self.clock.advance(31)
        self.assertTrue(self.breaker.allow("p"))
        self.breaker.release("p")
        self.assertTrue(self.breaker.allow("p"))

    def test_success_resets_failure_count(self) -> None:
        self.breaker.record_failure("p")
        self.breaker.record_success("p")
        self.breaker.record_failure("p")
        self.assertTrue(self.breaker.allow("p"))
        self.assertFalse(self.breaker.is_open("p"))


class ProviderFault(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class FakeCompletions:
    def __init__(self, outcomes: list) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes: list) -> None:
        self.completions = FakeCompletions(outcomes)
        self.chat = SimpleNamespace(completions=self.completions)


def _response(text: str, prompt: int = 10, completion: int = 5):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion),
    )


class ChatFailoverTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.breaker = CircuitBreaker(failure_threshold=2, reset_seconds=30, clock=self.clock)
        self.record_usage = patch.object(llm_module, "record_usage").start()
        self.addCleanup(patch.stopall)
        self.addCleanup(self._reset_llm)
        self._original_links = llm_module.links
        self._original_breaker = llm_module.breaker
        patch.object(llm_module, "breaker", self.breaker).start()

    def _reset_llm(self) -> None:
        llm_module.links = self._original_links
        llm_module.breaker = self._original_breaker

    def _wire(self, primary_outcomes: list, fallback_outcomes: list) -> tuple[FakeClient, FakeClient]:
        primary = FakeClient(primary_outcomes)
        fallback = FakeClient(fallback_outcomes)
        llm_module.links = [
            llm_module.ChatLink("primary", "model-a", primary),
            llm_module.ChatLink("fallback", "model-b", fallback),
        ]
        return primary, fallback

    def test_primary_success_does_not_touch_fallback(self) -> None:
        primary, fallback = self._wire([_response("سلام")], [_response("fallback")])

        result = llm_module.complete("sys", [], "سلام")

        self.assertEqual(result, "سلام")
        self.assertEqual(len(fallback.completions.calls), 0)
        self.assertEqual(primary.completions.calls[0]["model"], "model-a")
        self.assertEqual(primary.completions.calls[0]["max_tokens"], settings.llm_max_tokens)
        self.record_usage.assert_called_once()
        self.assertEqual(self.record_usage.call_args.args[0], "model-a")

    def test_primary_outage_fails_over_to_fallback(self) -> None:
        primary, fallback = self._wire(
            [ProviderFault("gateway down", 503)], [_response("از پشتیبان")]
        )

        result = llm_module.complete("sys", [], "سلام")

        self.assertEqual(result, "از پشتیبان")
        self.assertEqual(len(primary.completions.calls), 1)
        self.assertEqual(len(fallback.completions.calls), 1)
        self.assertEqual(fallback.completions.calls[0]["model"], "model-b")
        self.assertEqual(self.record_usage.call_args.args[0], "model-b")

    def test_open_breaker_skips_the_failed_provider(self) -> None:
        primary, fallback = self._wire(
            [ProviderFault("down", 503), ProviderFault("down", 503)],
            [_response("ok-1"), _response("ok-2"), _response("ok-3")],
        )

        self.assertEqual(llm_module.complete("sys", [], "1"), "ok-1")
        self.assertEqual(llm_module.complete("sys", [], "2"), "ok-2")
        self.assertEqual(llm_module.complete("sys", [], "3"), "ok-3")

        # Third call never reached the primary: it was still open in the breaker.
        self.assertEqual(len(primary.completions.calls), 2)
        self.assertEqual(len(fallback.completions.calls), 3)

    def test_half_open_after_reset_tries_primary_again(self) -> None:
        primary, fallback = self._wire(
            [ProviderFault("down", 503), ProviderFault("down", 503), _response("primary back")],
            [_response("ok-1"), _response("ok-2")],
        )
        llm_module.complete("sys", [], "1")
        llm_module.complete("sys", [], "2")
        self.clock.advance(31)

        self.assertEqual(llm_module.complete("sys", [], "3"), "primary back")
        self.assertEqual(len(primary.completions.calls), 3)

    def test_request_rejection_does_not_open_the_breaker(self) -> None:
        primary, fallback = self._wire(
            [ProviderFault("bad request", 400), ProviderFault("bad request", 400)],
            [_response("fallback-1"), _response("fallback-2")],
        )
        llm_module.complete("sys", [], "1")
        llm_module.complete("sys", [], "2")

        self.assertFalse(self.breaker.is_open("primary"))
        self.assertEqual(len(primary.completions.calls), 2)

    def test_all_providers_failing_raises_llm_unavailable(self) -> None:
        self._wire([ProviderFault("down", 503)], [ProviderFault("down", 503)])

        with self.assertRaises(llm_module.LLMUnavailable):
            llm_module.complete("sys", [], "سلام")


if __name__ == "__main__":
    unittest.main()
