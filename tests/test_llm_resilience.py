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
from app.ai.streaming import capture_deltas, current_delta_sink  # noqa: E402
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


def _stream_chunk(text: str | None):
    choices = [SimpleNamespace(delta=SimpleNamespace(content=text))] if text is not None else []
    return SimpleNamespace(choices=choices, usage=None)


def _usage_chunk(prompt: int, completion: int):
    return SimpleNamespace(
        choices=[],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion),
    )


def _stream_outcome(items: list):
    def generator():
        for item in items:
            if isinstance(item, Exception):
                raise item
            yield item

    return generator()


class FakeStreamCompletions:
    def __init__(self, outcomes: list) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeStreamClient:
    def __init__(self, outcomes: list) -> None:
        self.completions = FakeStreamCompletions(outcomes)
        self.chat = SimpleNamespace(completions=self.completions)


class ChatStreamTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.breaker = CircuitBreaker(failure_threshold=2, reset_seconds=30, clock=self.clock)
        self.record_usage = patch.object(llm_module, "record_usage").start()
        self.addCleanup(patch.stopall)
        self._original_links = llm_module.links
        self._original_breaker = llm_module.breaker
        self.addCleanup(self._reset_llm)
        patch.object(llm_module, "breaker", self.breaker).start()

    def _reset_llm(self) -> None:
        llm_module.links = self._original_links
        llm_module.breaker = self._original_breaker

    def _wire(self, primary_outcomes: list, fallback_outcomes: list | None = None):
        primary = FakeStreamClient(primary_outcomes)
        links = [llm_module.ChatLink("primary", "model-a", primary)]
        fallback = None
        if fallback_outcomes is not None:
            fallback = FakeStreamClient(fallback_outcomes)
            links.append(llm_module.ChatLink("fallback", "model-b", fallback))
        llm_module.links = links
        return primary, fallback

    def test_complete_streams_deltas_to_the_active_sink(self) -> None:
        primary, _ = self._wire([_stream_outcome([_stream_chunk("سلام "), _stream_chunk("دنیا")])])
        deltas: list[str] = []

        with capture_deltas(deltas.append):
            result = llm_module.complete("sys", [], "سلام")

        self.assertEqual(result, "سلام دنیا")
        self.assertEqual(deltas, ["سلام ", "دنیا"])
        self.assertTrue(primary.completions.calls[0]["stream"])
        self.assertEqual(primary.completions.calls[0]["max_tokens"], settings.llm_max_tokens)
        # No usage chunk from the provider -> estimated usage was recorded so metering works.
        self.record_usage.assert_called_once()
        model, usage = self.record_usage.call_args.args
        self.assertEqual(model, "model-a")
        self.assertGreater(usage.prompt_tokens, 0)
        self.assertGreater(usage.completion_tokens, 0)

    def test_provider_usage_chunk_wins_over_estimation(self) -> None:
        self._wire(
            [
                _stream_outcome(
                    [_stream_chunk("ok"), _usage_chunk(prompt=7, completion=3)]
                )
            ]
        )
        deltas: list[str] = []
        with capture_deltas(deltas.append):
            llm_module.complete("sys", [], "سلام")

        _model, usage = self.record_usage.call_args.args
        self.assertEqual((usage.prompt_tokens, usage.completion_tokens), (7, 3))
        self.assertEqual(deltas, ["ok"])

    def test_failover_before_first_token_uses_fallback(self) -> None:
        primary, fallback = self._wire(
            [_stream_outcome([ProviderFault("down", 503)])],
            [_stream_outcome([_stream_chunk("از پشتیبان")])],
        )
        deltas: list[str] = []
        with capture_deltas(deltas.append):
            result = llm_module.complete("sys", [], "سلام")

        self.assertEqual(result, "از پشتیبان")
        self.assertEqual(deltas, ["از پشتیبان"])
        self.assertEqual(len(primary.completions.calls), 1)
        self.assertEqual(len(fallback.completions.calls), 1)
        self.assertEqual(self.record_usage.call_args.args[0], "model-b")

    def test_mid_stream_failure_does_not_duplicate_text_on_fallback(self) -> None:
        primary, fallback = self._wire(
            [
                _stream_outcome(
                    [_stream_chunk("نیمه "), ProviderFault("connection reset", 503)]
                )
            ],
            [_stream_outcome([_stream_chunk("پشتیبان")])],
        )
        deltas: list[str] = []
        with self.assertRaises(llm_module.LLMUnavailable):
            with capture_deltas(deltas.append):
                llm_module.complete("sys", [], "سلام")

        self.assertEqual(deltas, ["نیمه "])
        self.assertEqual(len(fallback.completions.calls), 0)
        self.assertEqual(self.breaker.is_open("primary"), False)  # only 1 failure so far
        self.record_usage.assert_not_called()

    def test_allow_stream_false_keeps_internal_calls_non_streaming(self) -> None:
        non_streaming = FakeClient([_response("JSON خام")])
        llm_module.links = [llm_module.ChatLink("primary", "model-a", non_streaming)]
        deltas: list[str] = []
        with capture_deltas(deltas.append):
            result = llm_module.complete("sys", [], "سلام", allow_stream=False)

        self.assertEqual(result, "JSON خام")
        self.assertEqual(deltas, [])
        self.assertNotIn("stream", non_streaming.completions.calls[0])

    def test_capture_deltas_resets_after_an_exception(self) -> None:
        with self.assertRaises(RuntimeError):
            with capture_deltas(lambda _text: None):
                raise RuntimeError("boom")
        self.assertIsNone(current_delta_sink())


if __name__ == "__main__":
    unittest.main()
