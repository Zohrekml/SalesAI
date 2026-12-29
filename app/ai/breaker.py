import threading
import time
from dataclasses import dataclass
from typing import Callable


@dataclass
class _ProviderState:
    failures: int = 0
    opened_at: float | None = None
    half_open_in_flight: bool = False


class CircuitBreaker:
    """Process-wide half-open circuit breaker with one state per provider name.

    - Closed: calls pass. `failure_threshold` consecutive provider faults open the circuit.
    - Open: calls are rejected until `reset_seconds` have elapsed.
    - Half-open: exactly one trial call is allowed; success closes the circuit, failure re-opens
      it for another full window, and `release()` frees the trial slot without a verdict.

    Thread-safe: FastAPI runs sync endpoints in a thread pool while the Telegram bot runs on its
    own event loop, so several threads can reach the same breaker at once.
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        reset_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = max(1, int(failure_threshold))
        self._reset_seconds = max(0.0, float(reset_seconds))
        self._clock = clock
        self._lock = threading.Lock()
        self._states: dict[str, _ProviderState] = {}

    def _state(self, name: str) -> _ProviderState:
        return self._states.setdefault(name, _ProviderState())

    def allow(self, name: str) -> bool:
        with self._lock:
            state = self._state(name)
            if state.opened_at is None:
                return True
            if self._clock() - state.opened_at < self._reset_seconds:
                return False
            if state.half_open_in_flight:
                return False
            state.half_open_in_flight = True
            return True

    def record_success(self, name: str) -> None:
        with self._lock:
            self._states[name] = _ProviderState()

    def record_failure(self, name: str) -> None:
        with self._lock:
            state = self._state(name)
            if state.opened_at is not None:
                # The half-open trial failed: re-open for another full window.
                state.opened_at = self._clock()
                state.half_open_in_flight = False
                return
            state.failures += 1
            if state.failures >= self._threshold:
                state.opened_at = self._clock()
                state.failures = 0

    def release(self, name: str) -> None:
        """Frees a half-open trial slot without recording success or failure."""
        with self._lock:
            self._state(name).half_open_in_flight = False

    def is_open(self, name: str) -> bool:
        with self._lock:
            state = self._state(name)
            if state.opened_at is None:
                return False
            return self._clock() - state.opened_at < self._reset_seconds

    def reset(self) -> None:
        with self._lock:
            self._states.clear()
