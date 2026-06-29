import json
import re

VALID_INTENTS = {
    "needs_clarification",
    "browsing",
    "user_picks_one",
    "needs_info_on_suggested",
    "wants_similar",
    "buy_intent",
    "faq",
    "other",
}
VALID_MODES = {"explore", "product"}
VALID_STAGES = {"browsing", "considering", "ready_to_buy"}
VALID_VALUE_DRIVERS = {"low_price", "high_quality", "best_price_in_quality", "best_quality_in_price"}
VALID_OBJECTIONS = {"price", "uncertainty", "delay"}

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_DIGIT_MAP = str.maketrans(PERSIAN_DIGITS, "0123456789")


def parse_analyze_intent_response(raw: str, *, fallback_mode: str, fallback_stage: str | None) -> dict:
    """Parses analyze_intent's LLM JSON output defensively — a malformed or partial response
    (missing key, invalid literal, code-fenced JSON) falls back to keeping the conversation in
    its current mode/stage rather than crashing the turn or silently resetting state."""
    try:
        cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        data = {}

    intent = data.get("intent")
    if intent not in VALID_INTENTS:
        intent = "other"

    mode = data.get("mode")
    if mode not in VALID_MODES:
        mode = fallback_mode

    stage = data.get("stage")
    if stage not in VALID_STAGES:
        stage = fallback_stage or "browsing"

    value_driver = data.get("value_driver")
    if value_driver not in VALID_VALUE_DRIVERS:
        value_driver = None

    objection = data.get("objection")
    if objection not in VALID_OBJECTIONS:
        objection = None

    target_product_name = data.get("target_product_name")
    if not isinstance(target_product_name, str) or not target_product_name.strip():
        target_product_name = None

    return {
        "intent": intent,
        "mode": mode,
        "stage": stage,
        "value_driver": value_driver,
        "objection": objection,
        "target_product_name": target_product_name,
    }


def extract_price_filter(text: str) -> int | None:
    """Best-effort Persian/English number extraction (e.g. "زیر ۲ میلیون" -> 2_000_000), used to
    grow explore_filters incrementally as the customer mentions a budget across the conversation."""
    normalized = text.translate(_DIGIT_MAP)
    match = re.search(r"(\d[\d,.]*)", normalized)
    if not match:
        return None

    number = float(match.group(1).replace(",", ""))
    if "میلیون" in text:
        number *= 1_000_000
    elif "هزار" in text:
        number *= 1_000
    return int(number)


def extract_category_filter(text: str, categories: list[str]) -> str | None:
    for category in categories:
        if category in text:
            return category
    return None
