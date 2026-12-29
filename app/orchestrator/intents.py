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


PRICE_MAGNITUDES = {
    "هزار": 1_000,
    "هزارتا": 1_000,
    "میلیون": 1_000_000,
    "ملیون": 1_000_000,
    "میلیارد": 1_000_000_000,
}

_WORD_NUMBERS = {
    "یک": 1,
    "دو": 2,
    "سه": 3,
    "چهار": 4,
    "پنج": 5,
    "شش": 6,
    "هفت": 7,
    "هشت": 8,
    "نه": 9,
    "ده": 10,
    "پانزده": 15,
    "بیست": 20,
    "سی": 30,
    "چهل": 40,
    "پنجاه": 50,
    "شصت": 60,
    "هفتاد": 70,
    "هشتاد": 80,
    "نود": 90,
    "صد": 100,
    "دویست": 200,
    "سیصد": 300,
    "چهارصد": 400,
    "پانصد": 500,
    "پونصد": 500,
    "ششصد": 600,
    "هفتصد": 700,
    "هشتصد": 800,
    "نهصد": 900,
}

_NUMBER_TOKEN = re.compile(r"(?<!\d)(\d+(?:[.,٬٫]\d+)*)\s*(هزارتا|هزار|میلیون|ملیون|میلیارد)?")
_WORD_NUMBER_TOKEN = re.compile(
    r"(?<!\w)(" + "|".join(sorted(_WORD_NUMBERS, key=len, reverse=True)) + r")\s*(هزارتا|هزار|میلیون|ملیون|میلیارد)"
)

# Explicit money/price words: they override a size/model-looking prefix (e.g. "هر متر ۵۰۰ هزار").
_STRONG_PRICE_CUES = (
    "قیمت",
    "قیمتش",
    "تومان",
    "تومن",
    "تومنی",
    "تومنه",
    "ریال",
    "بودجه",
)
_WEAK_PRICE_CUES = ("زیر", "کمتر", "حداکثر", "تا", "بین", "ارزان", "گران")
_PRICE_CUES = _STRONG_PRICE_CUES + _WEAK_PRICE_CUES

# Sizes, model numbers and similar quantities look like prices but are not.
_IGNORE_BEFORE = ("مدل", "سایز", "شماره", "کد", "سانت", "اینچ", "متر")
_RANGE_SEPARATOR = re.compile(r"^\s*(?:تا|الی|-|–|—)\s*$")


def _cue_pattern(cue: str) -> re.Pattern:
    # Boundaries exclude letters (Persian/Latin) but allow a digit glued to the cue, so both
    # "۳۰۰ تومان" and "۳۰۰تومان" are recognized.
    return re.compile(rf"(?<![^\W\d_]){re.escape(cue)}(?![^\W\d_])")


_CUE_PATTERNS = {cue: _cue_pattern(cue) for cue in _PRICE_CUES}


def _to_number(raw: str) -> float:
    raw = raw.replace("٬", "").replace("٫", ".")
    if raw.count(".") > 1:
        raw = raw.replace(".", "")
    if "," in raw:
        parts = raw.split(",")
        # "1,5" is decimal; "1,500" and "1,500,000" are thousands separators.
        raw = ".".join(parts) if len(parts) == 2 and len(parts[1]) != 3 else "".join(parts)
    return float(raw)


def _has_cue(text: str, start: int, end: int, cues: tuple[str, ...]) -> bool:
    window = text[max(0, start - 18) : min(len(text), end + 18)]
    return any(_CUE_PATTERNS[cue].search(window) for cue in cues)


def _has_price_cue(text: str, start: int, end: int) -> bool:
    return _has_cue(text, start, end, _PRICE_CUES)


def extract_price_filter(text: str) -> int | None:
    """Extracts a budget from Persian/English text ("زیر ۲ میلیون", "۵۰۰ هزار",
    "دو میلیون", "مدل ۵ زیر ۲ میلیون", "قیمت هر متر ۵۰۰ هزار"). Numbers that belong to a
    model/size are ignored unless they carry a magnitude or an explicit price word; the second
    endpoint of a size range ("سایز ۴۲ تا ۴۴") is ignored as well. A bare small number next to
    a price cue is read as thousands, which is how shoppers usually say budgets."""
    normalized = text.translate(_DIGIT_MAP)
    candidates: list[tuple[int, float]] = []
    skipped_number_end: int | None = None

    for match in _NUMBER_TOKEN.finditer(normalized):
        preceding = normalized[max(0, match.start() - 20) : match.start()].split()
        last_word = preceding[-1] if preceding else ""
        ignored_context = any(word in last_word for word in _IGNORE_BEFORE)
        magnitude = match.group(2)
        has_strong_cue = _has_cue(normalized, match.start(), match.end(), _STRONG_PRICE_CUES)
        has_weak_cue = _has_cue(normalized, match.start(), match.end(), _WEAK_PRICE_CUES)

        if ignored_context and not magnitude and not has_strong_cue:
            skipped_number_end = match.end()
            continue
        if (
            skipped_number_end is not None
            and not has_strong_cue
            and _RANGE_SEPARATOR.match(normalized[skipped_number_end : match.start()])
        ):
            # Second endpoint of a size/model range like "سایز ۴۲ تا ۴۴".
            skipped_number_end = match.end()
            continue
        skipped_number_end = None

        try:
            value = _to_number(match.group(1))
        except ValueError:
            continue

        if magnitude:
            value *= PRICE_MAGNITUDES[magnitude]
            score = 1
        else:
            if value < 1000:
                value *= 1000
            score = 0

        if has_strong_cue or has_weak_cue:
            score += 2
        if score > 0:
            candidates.append((score, value))

    for match in _WORD_NUMBER_TOKEN.finditer(normalized):
        value = _WORD_NUMBERS[match.group(1)] * PRICE_MAGNITUDES[match.group(2)]
        score = 1
        if _has_price_cue(normalized, match.start(), match.end()):
            score += 2
        candidates.append((score, value))

    if not candidates:
        return None
    return int(max(candidates, key=lambda candidate: (candidate[0], candidate[1]))[1])


_CATEGORY_SPACE_RE = re.compile(r"[\s\u200c\u200d\u200e\u200f]+")


def _normalize_category_text(value: str) -> str:
    # Match regardless of ZWNJ/spacing ("لپ‌تاپ" vs "لپ تاپ") and Arabic vs Persian letters.
    value = (
        value.replace("ي", "ی")
        .replace("ك", "ک")
        .replace("ة", "ه")
        .replace("\u200c", " ")
    )
    return _CATEGORY_SPACE_RE.sub(" ", value).strip().lower()


def extract_category_filter(text: str, categories: list[str]) -> str | None:
    normalized_text = _normalize_category_text(text)
    for category in categories:
        normalized_category = _normalize_category_text(category)
        if normalized_category and normalized_category in normalized_text:
            return category
    return None
