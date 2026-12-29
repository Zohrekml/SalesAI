"""Diagnostic probe for the configured LLM/embedding provider (reads .env / environment).

Checks, without ever printing the API key:
  1. which model IDs the gateway lists via GET /models (if the endpoint supports it),
  2. a tiny chat completion with CHAT_MODEL,
  3. embeddings with EMBEDDING_MODEL (and common Alibaba/OpenAI alternatives) at the project's
     1536-dimensional vector size, reporting the returned dimension.

Run from the project root:
    .venv\\Scripts\\python.exe scripts\\probe_provider.py

Reads OPENAI_API_KEY, OPENAI_BASE_URL, CHAT_MODEL, EMBEDDING_MODEL, EMBEDDING_DIMENSIONS from
the environment or .env.
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except Exception:
    pass

from openai import OpenAI  # noqa: E402

TARGET_DIM = 1536
EMBEDDING_CANDIDATES = [
    "text-embedding-v4",  # Alibaba Model Studio (supports dimensions=1536)
    "text-embedding-v3",  # Alibaba Model Studio (1024/768/512 only)
    "text-embedding-3-small",
    "text-embedding-3-large",
]


def _mask(key: str) -> str:
    if not key:
        return "<empty>"
    prefix = key[:6] if len(key) > 6 else ""
    return f"{prefix}… (len={len(key)})"


def _err(exc: Exception) -> str:
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    message = ""
    if isinstance(body, dict):
        err = body.get("error", body)
        if isinstance(err, dict):
            message = f"{err.get('code') or err.get('type') or ''}: {err.get('message') or ''}"
        else:
            message = str(err)
    return f"HTTP {status} {message}".strip() if status else f"{type(exc).__name__}: {exc}"


def main() -> int:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    base_url = os.environ.get("OPENAI_BASE_URL", "").strip() or None
    chat_model = os.environ.get("CHAT_MODEL", "gpt-4o-mini").strip()
    embedding_model = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small").strip()
    try:
        requested_dim = int(os.environ.get("EMBEDDING_DIMENSIONS", "1536") or "1536")
    except ValueError:
        requested_dim = TARGET_DIM

    print(f"OPENAI_BASE_URL : {base_url or '<OpenAI default>'}")
    print(f"OPENAI_API_KEY  : {_mask(api_key)}")
    print(f"CHAT_MODEL      : {chat_model}")
    print(f"EMBEDDING_MODEL : {embedding_model} (requested dimensions={requested_dim})")
    if api_key.startswith("sk-sp-"):
        print(
            "NOTE: key prefix 'sk-sp-' looks like an Alibaba Token Plan key; Token Plan uses its "
            "own base URL from the console (not dashscope-intl.../compatible-mode/v1) and is "
            "meant for interactive coding tools, not application backends."
        )

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=20.0, max_retries=0)
    chat_ok = embedding_ok = False

    print("\n[1] GET /models")
    try:
        models = client.models.list()
        ids = [m.id for m in models.data]
        interesting = [m for m in ids if any(k in m.lower() for k in ("embed", "deepseek"))]
        print(f"    OK: {len(ids)} models listed")
        if interesting:
            print("    embed/deepseek models:", ", ".join(sorted(interesting)[:30]))
    except Exception as exc:
        print("    not available:", _err(exc))

    print("\n[2] chat completion")
    try:
        response = client.chat.completions.create(
            model=chat_model,
            messages=[{"role": "user", "content": "سلام، فقط بگو سلام"}],
            max_tokens=8,
            temperature=0,
        )
        text = (response.choices[0].message.content or "").strip()
        usage = getattr(response, "usage", None)
        print(f"    OK: model={response.model!r} reply={text!r}")
        if usage is not None:
            print(
                f"    usage: prompt={getattr(usage, 'prompt_tokens', '?')} "
                f"completion={getattr(usage, 'completion_tokens', '?')}"
            )
        chat_ok = True
    except Exception as exc:
        print("    FAILED:", _err(exc))

    print("\n[3] embeddings")
    candidates = [embedding_model] + [m for m in EMBEDDING_CANDIDATES if m != embedding_model]
    for model in candidates:
        dims = requested_dim if requested_dim > 0 else None
        try:
            kwargs = {"model": model, "input": "سلام"}
            if dims:
                kwargs["dimensions"] = dims
            response = client.embeddings.create(**kwargs)
            vector = response.data[0].embedding
            length = len(vector)
            ok = length == TARGET_DIM
            print(
                f"    {model} (dimensions={dims}): OK -> vector length {length} "
                f"{'✓ matches vector(1536)' if ok else '✗ does NOT match vector(1536)'}"
            )
            if ok:
                embedding_ok = True
                if model != embedding_model:
                    print(f"      -> suggest setting EMBEDDING_MODEL={model}")
            elif dims:
                # Retry without the dimensions param to distinguish "ignored" from "unsupported".
                try:
                    plain = client.embeddings.create(model=model, input="سلام")
                    print(f"      without dimensions param -> length {len(plain.data[0].embedding)}")
                except Exception as exc2:
                    print("      retry without dimensions failed:", _err(exc2))
        except Exception as exc:
            print(f"    {model} (dimensions={dims}): FAILED: {_err(exc)}")
            if dims:
                try:
                    plain = client.embeddings.create(model=model, input="سلام")
                    length = len(plain.data[0].embedding)
                    print(f"      without dimensions param: OK -> length {length}")
                except Exception:
                    pass

    print("\nverdict:")
    print(f"  chat      : {'OK' if chat_ok else 'FAILED'}")
    print(f"  embeddings: {'OK at 1536 dims' if embedding_ok else 'NOT usable at 1536 dims'}")
    if chat_ok and embedding_ok:
        print("  -> this provider works for the project with the current single-key OpenAI layout")
        return 0
    print("  -> not a drop-in match with the current .env; see the errors above")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
