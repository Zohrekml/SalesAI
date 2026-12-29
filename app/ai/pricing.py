from decimal import ROUND_HALF_UP, Decimal

from app.config import settings


def model_price_usd_per_mtok(model: str | None) -> tuple[float, float]:
    """Returns (input, output) USD per 1M tokens for a chat model."""
    if (
        model
        and settings.llm_fallback_model
        and model == settings.llm_fallback_model
        and model != settings.chat_model
    ):
        return (
            settings.llm_fallback_input_price_usd_per_mtok,
            settings.llm_fallback_output_price_usd_per_mtok,
        )
    return (settings.llm_input_price_usd_per_mtok, settings.llm_output_price_usd_per_mtok)


def toman_cost(
    model: str | None,
    prompt_tokens: int,
    completion_tokens: int,
    embedding_tokens: int = 0,
) -> Decimal:
    """Converts one turn's token usage to Toman using the configured price table and USD rate."""
    input_price, output_price = model_price_usd_per_mtok(model)
    usd = (
        (prompt_tokens or 0) * input_price
        + (completion_tokens or 0) * output_price
        + (embedding_tokens or 0) * settings.embedding_price_usd_per_mtok
    ) / 1_000_000
    toman = usd * settings.usd_toman_rate
    return Decimal(str(toman)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
