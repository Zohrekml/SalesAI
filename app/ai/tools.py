from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import embed_text, search_faqs
from app.config import settings
from app.core.catalog import CatalogService
from app.core.catalog import track_event as record_event
from app.db.models import EventType, Faq, Product

"""Deterministic tool layer. These are the only functions allowed to touch the database or
pgvector — the orchestrator's graph nodes call them directly as plain Python functions. Nothing
here is exposed to the LLM as an OpenAI function-calling tool: the model never decides whether or
how these run, the graph's routing does."""


def product_brief(product: Product) -> dict:
    return {
        "id": product.id,
        "title": product.title,
        "price": float(product.price),
        "category": product.category,
        "description": product.description,
        "stock": product.stock,
        "image_url": product.image_url,
    }


def product_search(
    session: Session,
    shop_id: int,
    query: str,
    *,
    category: str | None = None,
    max_price: float | None = None,
    connectivity: str | None = None,
) -> list[Product]:
    return CatalogService.search(
        session, shop_id, query, category=category, max_price=max_price, connectivity=connectivity
    )


def vector_search_products(
    session: Session,
    shop_id: int,
    query: str,
    *,
    category: str | None = None,
    max_price: float | None = None,
    top_k: int = 5,
) -> list[Product]:
    """Pure semantic lookup — no named-match shortcut, used by the explore fan-out's
    vector_search_explore node. Structured filtering on the same criteria is handled separately
    by sql_filter_explore so the two parallel branches stay decoupled."""
    query_embedding = embed_text(query)
    stmt = select(Product).where(Product.shop_id == shop_id, Product.embedding.isnot(None))
    if category:
        stmt = stmt.where(Product.category == category)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    return session.scalars(
        stmt.order_by(Product.embedding.cosine_distance(query_embedding)).limit(top_k)
    ).all()


def sql_filter_products(session: Session, shop_id: int, filters: dict, top_k: int = 10) -> list[Product]:
    """Structured-only lookup for explore_filters accumulated over the conversation (price,
    category, stock, tag/brand) — no embeddings involved."""
    stmt = select(Product).where(Product.shop_id == shop_id)
    if filters.get("category"):
        stmt = stmt.where(Product.category == filters["category"])
    if filters.get("max_price") is not None:
        stmt = stmt.where(Product.price <= filters["max_price"])
    if filters.get("min_price") is not None:
        stmt = stmt.where(Product.price >= filters["min_price"])
    if filters.get("in_stock_only"):
        stmt = stmt.where(Product.stock > 0)

    products = session.scalars(stmt.order_by(Product.price)).all()
    tag = filters.get("tag")
    if tag:
        products = [p for p in products if tag in (p.tags or [])]
    return products[:top_k]


def get_product(session: Session, shop_id: int, product_id: int) -> Product | None:
    product = session.get(Product, product_id)
    if product is None or product.shop_id != shop_id:
        return None
    return product


def search_faq(session: Session, shop_id: int, query: str, top_k: int = 3) -> list[Faq]:
    return search_faqs(session, shop_id, query, top_k=top_k)


def create_purchase_link(
    session: Session, shop_id: int, conversation_id: int | None, product_id: int
) -> str | None:
    """Wraps the admin-provided `product.purchase_url` in a `/r/{event_id}` redirect so the
    click can be tracked before sending the customer on to the real purchase page. There is no
    fake/demo URL generated — it is always the admin's own link."""
    product = get_product(session, shop_id, product_id)
    if product is None:
        return None
    event = record_event(
        session,
        shop_id,
        conversation_id,
        EventType.purchase_click,
        metadata={"product_id": product.id, "clicked": False},
        redirect_url=product.purchase_url,
    )
    return f"{settings.public_base_url}/r/{event.id}"


def track_event(
    session: Session,
    shop_id: int,
    conversation_id: int | None,
    event_type: str,
    metadata: dict | None = None,
) -> None:
    record_event(session, shop_id, conversation_id, EventType(event_type), metadata=metadata)
