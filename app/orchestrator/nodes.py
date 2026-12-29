from langchain_core.runnables import RunnableConfig
from langgraph.types import Send

from app.ai.llm import complete
from app.ai.prompts import (
    build_analyze_intent_prompt,
    build_ask_question_prompt,
    build_product_agent_prompt,
    build_suggest_products_prompt,
)
from app.ai.tools import (
    create_purchase_link,
    get_product,
    product_brief,
    search_faq,
    sql_filter_products,
    track_event,
    vector_search_products,
)
from app.core.catalog import (
    CatalogService,
    find_named_product,
    find_product_by_keyword,
    list_categories,
    list_products_by_ids,
)
from app.orchestrator.intents import extract_category_filter, extract_price_filter, parse_analyze_intent_response
from app.orchestrator.state import SalesAgentState


def _ctx(config: RunnableConfig):
    c = config["configurable"]
    return c["session"], c["shop"], c["conversation"]


def _history_and_user(state: SalesAgentState) -> tuple[list[dict], str]:
    """state['messages'] holds the full recent history plus the new user turn appended at the
    end (run_turn rebuilds this fresh every call) — split it the way `complete()` expects."""
    messages = state.get("messages", [])
    if not messages:
        return [], ""
    *history, last = messages
    return history, last.get("content", "")


def _without_image_url(items: list[dict]) -> list[dict]:
    """Drops image_url before products reach the LLM context — photos are sent to the customer
    as actual Telegram photos (see graph.run_turn), so the model must never echo a raw image
    link into the chat text."""
    return [{k: v for k, v in item.items() if k != "image_url"} for item in items]


def _context_without_images(context: list[dict]) -> list[dict]:
    return [
        {**item, "items": _without_image_url(item["items"])} if "items" in item else item
        for item in context
    ]


# ── analyze_intent ───────────────────────────────────────────────────────────


def analyze_intent(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, _ = _ctx(config)
    history, user_text = _history_and_user(state)

    current_mode = state.get("mode", "explore")
    current_product = get_product(session, shop.id, state["product_id"]) if state.get("product_id") else None
    recent_products = list_products_by_ids(session, shop.id, state.get("last_suggested_product_ids") or [])

    prompt = build_analyze_intent_prompt(
        shop,
        current_mode=current_mode,
        current_product_title=current_product.title if current_product else None,
        current_stage=state.get("stage"),
        recent_product_titles=[p.title for p in recent_products],
    )
    # Internal classification: never stream its raw JSON to the customer.
    raw = complete(prompt, history, user_text, allow_stream=False)
    parsed = parse_analyze_intent_response(raw, fallback_mode=current_mode, fallback_stage=state.get("stage"))
    intent = parsed["intent"]

    # Deterministic hard constraints extracted from the message. They are written here (not only
    # in sql_filter_explore) so every explore branch sees them in this same turn — the vector
    # branch runs in parallel with the SQL branch and would otherwise ignore a budget/category
    # stated for the first time. An explicit budget or category also overrides the LLM's
    # "needs_clarification": searching with a known constraint beats asking an extra question.
    filters = dict(state.get("explore_filters") or {})
    price_hint = extract_price_filter(user_text)
    if price_hint is not None:
        filters["max_price"] = price_hint
    category_hint = extract_category_filter(user_text, list_categories(session, shop.id))
    if category_hint:
        filters["category"] = category_hint

    new_mode = parsed["mode"]
    product_id = state.get("product_id")

    if new_mode == "product":
        target_name = parsed["target_product_name"]
        if target_name:
            # Resolve against the products we actually just suggested before falling back to a
            # shop-wide search — a reference like "اون یکی" only makes sense among recent_products,
            # and a full-catalog keyword match could otherwise land on an unrelated namesake.
            resolved = find_named_product(recent_products, target_name) or find_product_by_keyword(
                session, shop.id, target_name
            )
            if resolved is None:
                matches = CatalogService.search(session, shop.id, target_name, top_k=1)
                resolved = matches[0] if matches else None
            if resolved is not None:
                product_id = resolved.id
        if product_id is None:
            # Nothing to focus on yet — stay in explore rather than entering an empty product mode.
            new_mode = "explore"
    else:
        product_id = None

    if new_mode == "explore" and intent == "needs_clarification":
        if price_hint is not None or category_hint:
            intent = "browsing"

    return {
        "intent": intent,
        "mode": new_mode,
        "product_id": product_id,
        "explore_filters": filters,
        "stage": parsed["stage"],
        "value_driver": parsed["value_driver"] or state.get("value_driver"),
        "objection": parsed["objection"],
    }


def router_after_intent(state: SalesAgentState) -> list[str]:
    intent = state.get("intent")
    mode = state.get("mode", "explore")
    if mode == "explore" and intent == "needs_clarification":
        return ["ask_question"]
    if mode == "product" and intent == "buy_intent":
        return ["handle_purchase"]
    return []


def fan_out_explore(state: SalesAgentState) -> list[Send]:
    # "needs_info_on_suggested" intentionally falls through here too — it still fans out into
    # explore, but sql_filter_explore special-cases it to look up last_suggested_product_ids
    # directly instead of running a generic filter/search.
    if state.get("mode") != "explore" or state.get("intent") == "needs_clarification":
        return []
    return [
        Send("vector_search_explore", state),
        Send("sql_filter_explore", state),
        Send("vector_shop_info_explore", state),
    ]


def fan_out_product(state: SalesAgentState) -> list[Send]:
    if state.get("mode") != "product" or state.get("intent") == "buy_intent":
        return []
    return [
        Send("vector_search_product", state),
        Send("sql_query_product", state),
        Send("vector_shop_info_product", state),
    ]


# ── explore nodes ────────────────────────────────────────────────────────────


def ask_question(state: SalesAgentState, config: RunnableConfig) -> dict:
    _, shop, _ = _ctx(config)
    history, user_text = _history_and_user(state)
    reply = complete(build_ask_question_prompt(shop), history, user_text)
    return {"messages": [{"role": "assistant", "content": reply}]}


def vector_search_explore(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, _ = _ctx(config)
    _, user_text = _history_and_user(state)
    filters = state.get("explore_filters") or {}
    products = vector_search_products(
        session, shop.id, user_text, category=filters.get("category"), max_price=filters.get("max_price")
    )
    return {"retrieved_context": [{"type": "vector_products", "items": [product_brief(p) for p in products]}]}


def sql_filter_explore(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, _ = _ctx(config)
    _, user_text = _history_and_user(state)

    last_ids = state.get("last_suggested_product_ids") or []
    if state.get("intent") == "needs_info_on_suggested" and last_ids:
        # The customer is asking about products we already suggested ("قیمتشون چنده؟"), not
        # describing new criteria — pull those exact products instead of re-running a generic
        # filter that has no relation to what they're actually asking about.
        products = list_products_by_ids(session, shop.id, last_ids)
        return {
            "retrieved_context": [
                {
                    "type": "sql_products",
                    "items": [product_brief(p) for p in products],
                    "filters": state.get("explore_filters") or {},
                }
            ],
        }

    filters = dict(state.get("explore_filters") or {})
    price = extract_price_filter(user_text)
    if price is not None:
        filters["max_price"] = price
    category = extract_category_filter(user_text, list_categories(session, shop.id))
    if category:
        filters["category"] = category

    products = sql_filter_products(session, shop.id, filters)
    return {
        "explore_filters": filters,
        "retrieved_context": [
            {"type": "sql_products", "items": [product_brief(p) for p in products], "filters": filters}
        ],
    }


def vector_shop_info(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, conversation = _ctx(config)
    _, user_text = _history_and_user(state)
    faqs = search_faq(session, shop.id, user_text, top_k=3)
    if faqs:
        track_event(session, shop.id, conversation.id, "faq_asked", {"query": user_text})
    return {
        "retrieved_context": [
            {"type": "shop_info", "items": [{"question": f.question, "answer": f.answer} for f in faqs]}
        ]
    }


# How many products the explore prompt may see, and the minimum number that justifies fetching
# structured (SQL) extras when the semantic branch already found matches.
EXPLORE_PRODUCT_LIMIT = 6
EXPLORE_SQL_SUPPLEMENT_MIN = 3


def fuse_results_explore(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, conversation = _ctx(config)

    vector_products: dict[int, dict] = {}
    vector_order: list[int] = []
    sql_products: dict[int, dict] = {}
    sql_order: list[int] = []
    for item in state.get("retrieved_context", []):
        item_type = item.get("type")
        if item_type == "vector_products":
            for product in item["items"]:
                if product["id"] not in vector_products:
                    vector_products[product["id"]] = product
                    vector_order.append(product["id"])
        elif item_type == "sql_products":
            for product in item["items"]:
                if product["id"] not in sql_products:
                    sql_products[product["id"]] = product
                    sql_order.append(product["id"])

    # Hard constraints from explore_filters are authoritative: the vector branch runs in parallel
    # with the SQL branch and could return products outside a budget/category stated this turn.
    filters = state.get("explore_filters") or {}
    max_price = filters.get("max_price")
    category = filters.get("category")

    def passes_filters(product: dict) -> bool:
        if max_price is not None and product["price"] > float(max_price):
            return False
        if category and product.get("category") != category:
            return False
        return True

    # The semantic branch is the focused, relevance-ordered result set; keep it as the primary
    # context. The SQL branch returns every product matching the filters (cheapest first), and
    # merging all of it flooded the prompt with unrelated cheap accessories, burying the products
    # the customer actually asked about. SQL results are therefore only used to top up when the
    # semantic branch found too little (no embeddings, narrow filters, ...).
    selected = [vector_products[pid] for pid in vector_order if passes_filters(vector_products[pid])]
    target = EXPLORE_SQL_SUPPLEMENT_MIN if selected else EXPLORE_PRODUCT_LIMIT
    if len(selected) < target:
        seen = {p["id"] for p in selected}
        for pid in sql_order:
            if len(selected) >= target or len(selected) >= EXPLORE_PRODUCT_LIMIT:
                break
            product = sql_products[pid]
            if pid not in seen and passes_filters(product):
                selected.append(product)
                seen.add(pid)

    products = selected[:EXPLORE_PRODUCT_LIMIT]
    if state.get("value_driver") == "low_price":
        products.sort(key=lambda p: p["price"])

    for product in products:
        track_event(session, shop.id, conversation.id, "product_view", {"product_id": product["id"]})

    return {
        "retrieved_context": [{"type": "ranked_products", "items": products}],
        "last_suggested_product_ids": [p["id"] for p in products],
    }


def suggest_products(state: SalesAgentState, config: RunnableConfig) -> dict:
    _, shop, _ = _ctx(config)
    history, user_text = _history_and_user(state)
    context = [item for item in state.get("retrieved_context", []) if item.get("type") in ("ranked_products", "shop_info")]
    context = _context_without_images(context)
    prompt = build_suggest_products_prompt(
        shop, stage=state.get("stage"), value_driver=state.get("value_driver"), context=context
    )
    reply = complete(prompt, history, user_text)
    return {"messages": [{"role": "assistant", "content": reply}]}


# ── product nodes ────────────────────────────────────────────────────────────


def vector_search_product(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, _ = _ctx(config)
    _, user_text = _history_and_user(state)

    product = get_product(session, shop.id, state["product_id"]) if state.get("product_id") else None
    if product is None:
        return {"retrieved_context": [{"type": "product_info", "items": []}]}

    faqs = search_faq(session, shop.id, f"{product.title} {user_text}", top_k=3)
    return {"retrieved_context": [{"type": "product_info", "items": [{"question": f.question, "answer": f.answer} for f in faqs]}]}


def sql_query_product(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, _ = _ctx(config)
    product = get_product(session, shop.id, state["product_id"]) if state.get("product_id") else None
    if product is None:
        return {"retrieved_context": [{"type": "product_details", "items": []}]}
    return {"retrieved_context": [{"type": "product_details", "items": [product_brief(product)]}]}


def vector_shop_info_explore(state: SalesAgentState, config: RunnableConfig) -> dict:
    return vector_shop_info(state, config)


def vector_shop_info_product(state: SalesAgentState, config: RunnableConfig) -> dict:
    return vector_shop_info(state, config)


def fuse_context_product(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, conversation = _ctx(config)

    details: list[dict] = []
    faq_items: list[dict] = []
    shop_info: list[dict] = []
    for item in state.get("retrieved_context", []):
        if item["type"] == "product_details":
            details = item["items"]
        elif item["type"] == "product_info":
            faq_items = item["items"]
        elif item["type"] == "shop_info":
            shop_info = item["items"]

    urgency = any(product.get("stock") is not None and product["stock"] <= 3 for product in details)
    if state.get("product_id"):
        track_event(session, shop.id, conversation.id, "product_view", {"product_id": state["product_id"]})

    return {
        "retrieved_context": [
            {"type": "product_context", "items": details, "faq": faq_items, "shop_info": shop_info, "urgency": urgency}
        ]
    }


def product_agent(state: SalesAgentState, config: RunnableConfig) -> dict:
    _, shop, _ = _ctx(config)
    history, user_text = _history_and_user(state)
    context = [item for item in state.get("retrieved_context", []) if item.get("type") == "product_context"]
    context = _context_without_images(context)
    prompt = build_product_agent_prompt(
        shop,
        stage=state.get("stage"),
        value_driver=state.get("value_driver"),
        objection=state.get("objection"),
        context=context,
    )
    reply = complete(prompt, history, user_text)
    return {"messages": [{"role": "assistant", "content": reply}]}


def handle_purchase(state: SalesAgentState, config: RunnableConfig) -> dict:
    session, shop, conversation = _ctx(config)

    product_id = state.get("product_id")
    if product_id is None:
        return {"messages": [{"role": "assistant", "content": "هنوز محصول مشخصی برای خرید انتخاب نشده؛ کدوم محصول رو می‌خواید؟"}]}

    url = create_purchase_link(session, shop.id, conversation.id, product_id)
    product = get_product(session, shop.id, product_id)
    if url is None or product is None:
        return {"messages": [{"role": "assistant", "content": "متاسفانه این محصول در حال حاضر قابل خریداری نیست."}]}

    text = f"عالی! «{product.title}» با قیمت {int(product.price):,} تومان موجود است. برای خرید روی لینک زیر بزنید:\n{url}"
    return {"messages": [{"role": "assistant", "content": text}]}
