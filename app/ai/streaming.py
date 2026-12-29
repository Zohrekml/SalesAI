import contextvars
import logging
from contextlib import contextmanager
from typing import Callable, Iterator

logger = logging.getLogger(__name__)

# Context-local callback that receives answer deltas while a streaming turn is running. It is
# set by ChatService.send(on_delta=...) and read by app.ai.llm.complete(); contextvars keep
# concurrent turns on different threads/event loops isolated.
_sink: contextvars.ContextVar[Callable[[str], None] | None] = contextvars.ContextVar(
    "llm_delta_sink", default=None
)


@contextmanager
def capture_deltas(sink: Callable[[str], None]) -> Iterator[None]:
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


def current_delta_sink() -> Callable[[str], None] | None:
    return _sink.get()


def emit_delta(text: str) -> None:
    """Pushes an answer chunk to the active sink (if any). Sink errors (e.g. a disconnected
    client) are logged and swallowed so they can never break the model call or the turn."""
    if not text:
        return
    sink = _sink.get()
    if sink is None:
        return
    try:
        sink(text)
    except Exception:
        logger.warning("delta sink failed; continuing without streaming this chunk", exc_info=True)
