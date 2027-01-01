import re

# Appearance defaults for the website widget (stored per shop in ShopChannel.config for the web
# channel, so no schema migration is needed).
DEFAULT_WIDGET_COLOR = "#c05a2e"
DEFAULT_WIDGET_POSITION = "right"
WIDGET_POSITIONS = ("left", "right")
LEGACY_STARTER_PLACEHOLDER = "how can i help you?"

_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def normalize_widget_color(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not _COLOR_RE.match(candidate):
        return None
    return candidate.lower()


def widget_settings_from_config(config: dict | None) -> tuple[str, str]:
    """Returns (color, position) from a channel config dict, falling back to defaults."""
    config = config if isinstance(config, dict) else {}
    color = normalize_widget_color(config.get("widget_color")) or DEFAULT_WIDGET_COLOR
    position = config.get("widget_position")
    if position not in WIDGET_POSITIONS:
        position = DEFAULT_WIDGET_POSITION
    return color, position


def starter_messages_for_widget(messages) -> list[str]:
    """Cleans the shop's starter messages for widget quick-reply chips: drops blanks and the
    legacy English default placeholder, removes duplicates, keeps order, caps at 4."""
    result: list[str] = []
    for item in messages or []:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if not text or text.lower() == LEGACY_STARTER_PLACEHOLDER:
            continue
        if text not in result:
            result.append(text)
        if len(result) >= 4:
            break
    return result
