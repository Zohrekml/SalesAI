from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    """Limits are enforced per shop. Monthly/daily counts are stored in usage_records; the
    per-minute limit is shared through Redis so every worker applies the same budget."""

    name: str
    label: str
    monthly_turns: int
    daily_turns: int
    turns_per_minute: int


PLANS: dict[str, Plan] = {
    "free": Plan("free", "رایگان", 500, 50, 8),
    "standard": Plan("standard", "استاندارد", 5000, 500, 20),
    "pro": Plan("pro", "حرفه‌ای", 30000, 2000, 60),
}

DEFAULT_PLAN = "free"


def plan_for(shop) -> Plan:
    return PLANS.get(getattr(shop, "plan", DEFAULT_PLAN) or DEFAULT_PLAN, PLANS[DEFAULT_PLAN])
