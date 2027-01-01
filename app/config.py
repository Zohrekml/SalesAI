from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_SECRETS = {
    "dev-secret-change-me",
    "change-this-to-a-long-random-string",
    "change-me",
    "changeme",
    "your-secret-key",
    "secret",
}
_PLACEHOLDER_SECRET_MARKERS = ("change-this", "change-me", "changeme", "your-secret", "example")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str
    openai_base_url: str | None = None
    telegram_bot_token: str
    # Optional @BotFather username (without @). When empty the app asks Telegram getMe once and
    # caches the answer; setting it avoids any network call on the onboarding page.
    telegram_bot_username: str = ""
    # Bale (Iranian messenger) bot, whose Bot API is based on Telegram's Bot API. Leave the token
    # empty to keep Bale disabled; the username is used to build https://ble.ir/<bot>?start=...
    # deep links on the onboarding page (e.g. SalesAssistantBot).
    bale_bot_token: str = ""
    bale_bot_username: str = ""
    bale_api_base: str = "https://tapi.bale.ai/bot"
    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    public_base_url: str = "http://localhost:8000"
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    jwt_secret_key: str

    # Per-message guardrails. Quota/billing itself lives in the admission layer
    # (app/core/quota.py); these stop a single chat from becoming an unbounded prompt.
    max_message_chars: int = 1500
    message_cooldown_seconds: float = 2.0

    # Optional Telegram chat id that receives a notification for every new pricing-page lead.
    platform_admin_telegram_chat_id: str = ""

    # Optional local proxy for reaching api.telegram.org (e.g. http://127.0.0.1:7890 for Clash or
    # http://127.0.0.1:10809 for v2rayN's HTTP inbound). SOCKS5 URLs additionally need `httpx[socks]`.
    telegram_proxy: str = ""

    # LLM resilience (app/ai/llm.py, app/ai/breaker.py): reply token ceiling, request timeout,
    # and an optional second OpenAI-compatible provider that takes over when the primary fails.
    llm_timeout_seconds: float = 20.0
    llm_max_tokens: int = 500
    llm_fallback_api_key: str = ""
    llm_fallback_base_url: str = ""
    llm_fallback_model: str = ""
    breaker_failure_threshold: int = 3
    breaker_reset_seconds: float = 30.0

    # Cost controls, in Toman (prices are USD per 1M tokens). Used to meter each turn's real
    # model spend and to roll long/expensive conversations into a fresh one.
    usd_toman_rate: float = 300_000.0
    llm_input_price_usd_per_mtok: float = 0.15
    llm_output_price_usd_per_mtok: float = 0.60
    llm_fallback_input_price_usd_per_mtok: float = 0.0
    llm_fallback_output_price_usd_per_mtok: float = 0.0
    embedding_price_usd_per_mtok: float = 0.02
    # Vector width of the pgvector columns (fixed at 1536 by the schema). Passed to the
    # embeddings API as `dimensions` when > 0, which providers like Alibaba's text-embedding-v4
    # need (their default is 1024). Set to 0 to omit the parameter (e.g. a gateway that rejects it).
    embedding_dimensions: int = 1536
    max_turns_per_conversation: int = 20
    max_cost_per_conversation_toman: float = 3000.0

    # Conversation memory: once more than `summary_trigger_messages` messages are not yet
    # covered by the running summary, all but the newest `summary_keep_recent` are folded into
    # the summary with one LLM call, keeping long conversations coherent and bounded.
    summary_trigger_messages: int = 20
    summary_keep_recent: int = 6
    summary_max_tokens: int = 300

    @field_validator("jwt_secret_key")
    @classmethod
    def jwt_secret_must_be_strong(cls, value: str) -> str:
        value = value.strip()
        lowered = value.lower()
        if (
            len(value) < 32
            or len(set(value)) < 8
            or lowered in _PLACEHOLDER_SECRETS
            or any(marker in lowered for marker in _PLACEHOLDER_SECRET_MARKERS)
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be a random secret of at least 32 characters "
                "(not the example/placeholder value)"
            )
        return value

    arvan_access_key: str = ""
    arvan_secret_key: str = ""
    arvan_bucket_name: str = "testimage"
    arvan_region: str = "ir-thr-at1"
    arvan_endpoint_url: str = "https://s3.ir-thr-at1.arvanstorage.ir"


settings = Settings()
