import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.state_store import RedisStateStore
from app.db.models import Conversation, ConversationMode, Message, MessageRole, Shop
from app.orchestrator import nodes
from app.orchestrator.state import SalesAgentState, to_persisted_dict

HISTORY_LIMIT = 12


def _build_graph():
    graph = StateGraph(SalesAgentState)

    graph.add_node("analyze_intent", nodes.analyze_intent)

    # explore
    graph.add_node("ask_question", nodes.ask_question)
    graph.add_node("vector_search_explore", nodes.vector_search_explore)
    graph.add_node("sql_filter_explore", nodes.sql_filter_explore)
    graph.add_node("vector_shop_info_explore", nodes.vector_shop_info_explore)
    graph.add_node("fuse_results_explore", nodes.fuse_results_explore)
    graph.add_node("suggest_products", nodes.suggest_products)

    # product
    graph.add_node("vector_search_product", nodes.vector_search_product)
    graph.add_node("sql_query_product", nodes.sql_query_product)
    graph.add_node("vector_shop_info_product", nodes.vector_shop_info_product)
    graph.add_node("fuse_context_product", nodes.fuse_context_product)
    graph.add_node("product_agent", nodes.product_agent)
    graph.add_node("handle_purchase", nodes.handle_purchase)

    graph.add_edge(START, "analyze_intent")

    # analyze_intent fans out to up to three independently-gated groups in the same super-step:
    # the direct ask/purchase shortcuts, the explore fan-out, and the product fan-out. Each path
    # function returns an empty list when its branch doesn't apply this turn, so only the one
    # matching the current mode/intent actually fires.
    graph.add_conditional_edges("analyze_intent", nodes.router_after_intent, ["ask_question", "handle_purchase"])
    graph.add_conditional_edges(
        "analyze_intent",
        nodes.fan_out_explore,
        ["vector_search_explore", "sql_filter_explore", "vector_shop_info_explore"],
    )
    graph.add_conditional_edges(
        "analyze_intent",
        nodes.fan_out_product,
        ["vector_search_product", "sql_query_product", "vector_shop_info_product"],
    )

    # explore fan-out → fuse
    graph.add_edge("vector_search_explore", "fuse_results_explore")
    graph.add_edge("sql_filter_explore", "fuse_results_explore")
    graph.add_edge("vector_shop_info_explore", "fuse_results_explore")
    graph.add_edge("fuse_results_explore", "suggest_products")
    graph.add_edge("suggest_products", END)
    graph.add_edge("ask_question", END)

    # product fan-out → fuse
    graph.add_edge("vector_search_product", "fuse_context_product")
    graph.add_edge("sql_query_product", "fuse_context_product")
    graph.add_edge("vector_shop_info_product", "fuse_context_product")
    graph.add_edge("fuse_context_product", "product_agent")
    graph.add_edge("product_agent", END)
    graph.add_edge("handle_purchase", END)

    return graph


_graph_builder = _build_graph()

# The checkpointer only needs to coordinate this single invocation's Send-based fan-out/
# fan-in (see run_turn) — durable cross-turn state lives in Redis/Postgres. LangGraph
# Platform/Studio (`langgraph dev`) manages its own persistence and rejects a custom
# checkpointer, so that variant is compiled without one.
_compiled_graph = _graph_builder.compile(checkpointer=MemorySaver())
graph = _graph_builder.compile()


def _load_persisted_state(shop: Shop, conversation: Conversation) -> dict:
    cached = RedisStateStore.get(shop.id, conversation.id)
    if cached is not None:
        return cached

    state = conversation.state or {}
    # On a cache miss (Redis cold/restarted), a sales conversation must not silently fall back
    # to exploration mode just because no turn has been persisted to conversation.state yet.
    default_mode = (
        "product"
        if getattr(conversation, "mode", None) in (ConversationMode.sales, "sales")
        else "explore"
    )
    return {
        "mode": state.get("mode") or default_mode,
        "product_id": state.get("product_id") or conversation.product_id,
        "explore_filters": state.get("explore_filters", {}),
        "stage": state.get("stage", "browsing"),
        "value_driver": state.get("value_driver"),
        "objection": state.get("objection"),
        "last_suggested_product_ids": state.get("last_suggested_product_ids", []),
    }


def run_turn(session: Session, conversation: Conversation, shop: Shop, user_text: str) -> str:
    history_rows = session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(HISTORY_LIMIT)
    ).all()
    history = [{"role": m.role.value, "content": m.content} for m in reversed(history_rows)]

    session.add(Message(conversation_id=conversation.id, role=MessageRole.user, content=user_text))

    persisted = _load_persisted_state(shop, conversation)
    turn_state: SalesAgentState = {
        **persisted,
        "shop_id": shop.id,
        "messages": history + [{"role": "user", "content": user_text}],
        "retrieved_context": [],
    }

    # Durable cross-turn state lives in Redis/Postgres (see _load_persisted_state and the
    # writeback below), so every turn runs as its own fresh thread.
    config = {
        "configurable": {
            "thread_id": str(uuid.uuid4()),
            "session": session,
            "shop": shop,
            "conversation": conversation,
        }
    }
    result = _compiled_graph.invoke(turn_state, config=config)

    new_persisted = to_persisted_dict(result)
    RedisStateStore.set(shop.id, conversation.id, new_persisted)
    conversation.state = {**(conversation.state or {}), **new_persisted}

    assistant_messages = [m["content"] for m in result.get("messages", []) if m.get("role") == "assistant"]
    reply = assistant_messages[-1] if assistant_messages else ""

    # No commit here: the caller (ChatService.send) commits the assistant reply, state and usage
    # record in one transaction so a turn and its quota accounting cannot diverge.
    session.add(Message(conversation_id=conversation.id, role=MessageRole.assistant, content=reply))
    return reply