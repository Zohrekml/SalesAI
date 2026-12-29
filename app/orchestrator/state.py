import operator
from typing import Literal

from typing_extensions import Annotated, TypedDict

Mode = Literal["explore", "product"]
Stage = Literal["browsing", "considering", "ready_to_buy"]
ValueDriver = Literal["low_price", "high_quality", "best_price_in_quality", "best_quality_in_price"]
Objection = Literal["price", "uncertainty", "delay"]


class SalesAgentState(TypedDict, total=False):
    # زیرساخت مکالمه
    messages: Annotated[list[dict], operator.add]
    shop_id: int
    mode: Mode
    product_id: int | None
    # خلاصهٔ پیام‌های قدیمی‌ترِ گفتگو (وقتی تعداد پیام‌ها از آستانه بگذرد ساخته می‌شود)
    summary: str | None

    # retrieval — per-turn scratch, reset to [] at the start of every turn
    retrieved_context: Annotated[list[dict], operator.add]
    explore_filters: dict
    intent: str | None

    # تشخیص خریدار
    stage: Stage | None
    value_driver: ValueDriver | None

    # رفتار فروش
    objection: Objection | None

    # یادآوری محصولاتی که در fuse_results_explore اخیراً پیشنهاد شده‌اند — برای اینکه
    # analyze_intent بتواند انتخاب کاربر ("همون دومی" / اسم محصول) را در نوبت بعد تشخیص دهد
    last_suggested_product_ids: list[int]


PERSISTED_FIELDS = (
    "mode",
    "product_id",
    "explore_filters",
    "intent",
    "stage",
    "value_driver",
    "objection",
    "last_suggested_product_ids",
    "summary",
)


def to_persisted_dict(state: SalesAgentState) -> dict:
    return {key: state.get(key) for key in PERSISTED_FIELDS if key in state}


def initial_state(shop_id: int, mode: Mode, product_id: int | None) -> dict:
    return {
        "shop_id": shop_id,
        "mode": mode,
        "product_id": product_id,
        "explore_filters": {},
        "intent": None,
        "summary": None,
        "stage": "browsing",
        "value_driver": None,
        "objection": None,
        "last_suggested_product_ids": [],
    }
