import contextvars
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator


@dataclass
class UsageMeter:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str | None = None


_current: contextvars.ContextVar[UsageMeter | None] = contextvars.ContextVar(
    "llm_usage_meter", default=None
)


@contextmanager
def meter() -> Iterator[UsageMeter]:
    """Collects token usage from every LLM call inside the block. Context-local, so parallel
    turns (or Telegram updates handled concurrently) never mix their numbers."""
    usage = UsageMeter()
    token = _current.set(usage)
    try:
        yield usage
    finally:
        _current.reset(token)


def record_usage(model: str | None, usage) -> None:
    """Called by the LLM client after each completion. Silently no-ops outside a meter so
    scripts and one-off calls do not need to open one."""
    current = _current.get()
    if current is None or usage is None:
        return
    current.calls += 1
    current.prompt_tokens += getattr(usage, "prompt_tokens", 0) or 0
    current.completion_tokens += getattr(usage, "completion_tokens", 0) or 0
    current.model = model or current.model
