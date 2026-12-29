import logging
from dataclasses import dataclass
from types import SimpleNamespace

from openai import OpenAI

from app.ai.breaker import CircuitBreaker
from app.ai.streaming import current_delta_sink, emit_delta
from app.ai.usage import estimate_embedding_tokens, record_usage
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatLink:
    name: str
    model: str
    client: OpenAI


def _build_links() -> list[ChatLink]:
    has_fallback = bool(settings.llm_fallback_base_url)
    links = [
        ChatLink(
            "primary",
            settings.chat_model,
            OpenAI(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                timeout=settings.llm_timeout_seconds,
                # When a second provider exists it is the retry; do not stall on the first.
                max_retries=0 if has_fallback else 1,
            ),
        )
    ]
    if has_fallback:
        links.append(
            ChatLink(
                "fallback",
                settings.llm_fallback_model or settings.chat_model,
                OpenAI(
                    api_key=settings.llm_fallback_api_key or settings.openai_api_key,
                    base_url=settings.llm_fallback_base_url,
                    timeout=settings.llm_timeout_seconds,
                    max_retries=1,
                ),
            )
        )
    return links


# The chain is built once from settings; tests swap `app.ai.llm.links` / `breaker` directly.
links = _build_links()
# Primary client, kept for embeddings.py (which uses the same OpenAI-compatible gateway).
client = links[0].client

breaker = CircuitBreaker(
    failure_threshold=settings.breaker_failure_threshold,
    reset_seconds=settings.breaker_reset_seconds,
)


class LLMUnavailable(RuntimeError):
    """Every provider in the chain failed or is currently open in the circuit breaker."""


def _is_provider_fault(exc: Exception) -> bool:
    """Auth/quota/rate-limit/timeout/5xx signals mean the provider itself is unhealthy and should
    trip the breaker. A 400/404/422 means the provider answered and rejected the request, so the
    breaker stays closed (the next provider is still tried) — mirroring typical gateway semantics."""
    status = getattr(exc, "status_code", None)
    if status is None:
        return True
    return status in (401, 402, 403, 408, 409, 429) or status >= 500


def chat(
    messages: list[dict],
    *,
    temperature: float = 0.7,
    max_tokens: int | None = None,
) -> str:
    token_budget = max_tokens or settings.llm_max_tokens
    last_error: Exception | None = None
    tried = False
    for link in links:
        if not breaker.allow(link.name):
            last_error = last_error or LLMUnavailable(f"provider {link.name} is open")
            continue
        tried = True
        try:
            response = link.client.chat.completions.create(
                model=link.model,
                messages=messages,
                temperature=temperature,
                max_tokens=token_budget,
            )
            text = (response.choices[0].message.content or "").strip()
        except Exception as exc:
            if _is_provider_fault(exc):
                breaker.record_failure(link.name)
                logger.warning("chat provider %s failed (%s); trying next", link.name, exc)
            else:
                # The provider is reachable; this request was rejected, not an outage.
                breaker.record_success(link.name)
                logger.warning("chat provider %s rejected request: %s", link.name, exc)
            last_error = exc
            continue
        breaker.record_success(link.name)
        record_usage(link.model, response.usage)
        return text
    if last_error is None or not tried:
        last_error = LLMUnavailable("no LLM provider available")
    raise LLMUnavailable(str(last_error)) from last_error


def _estimated_prompt_tokens(messages: list[dict]) -> int:
    return sum(estimate_embedding_tokens(str(m.get("content") or "")) for m in messages)


def chat_stream(
    messages: list[dict],
    *,
    temperature: float = 0.7,
    max_tokens: int | None = None,
):
    """Streaming counterpart of `chat()`: yields answer deltas as they arrive. Failover only
    happens while nothing has been yielded yet — switching providers after tokens reached the
    customer would duplicate the prefix. When the provider does not report usage on the stream
    (OpenAI-compatible gateways vary), token usage is estimated so cost metering still works."""
    token_budget = max_tokens or settings.llm_max_tokens
    last_error: Exception | None = None
    tried = False
    for link in links:
        if not breaker.allow(link.name):
            last_error = last_error or LLMUnavailable(f"provider {link.name} is open")
            continue
        tried = True
        emitted = False
        parts: list[str] = []
        usage = None
        try:
            stream = link.client.chat.completions.create(
                model=link.model,
                messages=messages,
                temperature=temperature,
                max_tokens=token_budget,
                stream=True,
            )
            for chunk in stream:
                chunk_usage = getattr(chunk, "usage", None)
                if chunk_usage is not None:
                    usage = chunk_usage
                choices = getattr(chunk, "choices", None) or []
                if not choices:
                    continue
                delta = getattr(choices[0], "delta", None)
                content = getattr(delta, "content", None) if delta is not None else None
                if content:
                    emitted = True
                    parts.append(content)
                    yield content
        except Exception as exc:
            if not emitted:
                if _is_provider_fault(exc):
                    breaker.record_failure(link.name)
                    logger.warning("chat stream provider %s failed (%s); trying next", link.name, exc)
                else:
                    breaker.record_success(link.name)
                    logger.warning("chat stream provider %s rejected request: %s", link.name, exc)
                last_error = exc
                continue
            # Mid-stream failure: fail over would duplicate text already shown, so stop here.
            breaker.record_failure(link.name)
            logger.warning("chat stream provider %s failed mid-stream: %s", link.name, exc)
            raise LLMUnavailable(f"stream interrupted: {exc}") from exc

        breaker.record_success(link.name)
        if usage is None:
            full_text = "".join(parts)
            usage = SimpleNamespace(
                prompt_tokens=_estimated_prompt_tokens(messages),
                completion_tokens=estimate_embedding_tokens(full_text),
            )
        record_usage(link.model, usage)
        return
    if last_error is None or not tried:
        last_error = LLMUnavailable("no LLM provider available")
    raise LLMUnavailable(str(last_error)) from last_error


def complete(
    system_prompt: str,
    history: list[dict],
    user_message: str,
    *,
    temperature: float = 0.7,
    max_tokens: int | None = None,
    allow_stream: bool = True,
) -> str:
    """Plain chat completion — no tool-calling. The orchestrator graph decides which tool to run
    and what data to retrieve *before* calling this; the model only ever sees already-retrieved
    structured context and phrases a reply or classifies an intent. It cannot query the database
    itself, by construction. Requests walk the provider chain (primary → optional fallback) with
    per-provider timeout and a shared circuit breaker.

    When a delta sink is active (streaming turn) and `allow_stream` is true, the call streams
    tokens to the sink while still returning the full reply. Internal calls that are not the
    customer-facing answer (intent classification, conversation summarization) pass
    `allow_stream=False` so their raw output is never shown to the customer."""
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})
    if allow_stream and current_delta_sink() is not None:
        parts: list[str] = []
        for delta in chat_stream(messages, temperature=temperature, max_tokens=max_tokens):
            parts.append(delta)
            emit_delta(delta)
        return "".join(parts).strip()
    return chat(messages, temperature=temperature, max_tokens=max_tokens)
