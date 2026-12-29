import json
import logging
import queue
import threading
from typing import Callable, Iterator

from app.core.quota import QuotaExceeded

logger = logging.getLogger(__name__)

SERVICE_DOWN_DETAIL = "سرویس پاسخ‌گویی موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید."


def sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream_chat_events(
    producer: Callable[[Callable[[str], None]], dict], *, log_context: str
) -> Iterator[str]:
    """Runs `producer(on_delta)` in a worker thread and yields SSE strings: `delta` events as
    answer tokens arrive, then exactly one `done` (carrying the producer's payload) or `error`
    event. The producer opens its own DB session, so the request-scoped session is never shared
    across threads and a client disconnect does not interrupt persistence of the turn."""
    events: queue.Queue = queue.Queue()

    def worker() -> None:
        try:
            payload = producer(lambda delta: events.put(("delta", delta)))
            events.put(("done", payload))
        except QuotaExceeded as exc:
            events.put(("quota", exc))
        except Exception:
            logger.exception("streaming turn failed: %s", log_context)
            events.put(("error", SERVICE_DOWN_DETAIL))

    threading.Thread(target=worker, name="chat-stream", daemon=True).start()

    while True:
        kind, payload = events.get()
        if kind == "delta":
            yield sse_event("delta", {"text": payload})
        elif kind == "done":
            yield sse_event("done", payload)
            return
        elif kind == "quota":
            data: dict = {"detail": payload.detail}
            if payload.retry_after:
                data["retry_after"] = payload.retry_after
            yield sse_event("error", data)
            return
        else:
            yield sse_event("error", {"detail": payload})
            return
