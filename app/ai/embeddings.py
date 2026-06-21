from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm import client
from app.config import settings
from app.core.catalog import filter_by_connectivity, format_product
from app.db.models import Faq, Product


def embed_text(text: str) -> list[float]:
    response = client.embeddings.create(model=settings.embedding_model, input=text)
    return response.data[0].embedding


def _search_faqs(session: Session, shop_id: int, query_embedding: list[float], top_k: int) -> list[Faq]:
    return session.scalars(
        select(Faq)
        .where(Faq.shop_id == shop_id, Faq.embedding.isnot(None))
        .order_by(Faq.embedding.cosine_distance(query_embedding))
        .limit(top_k)
    ).all()


def retrieve_faq_context(session: Session, shop_id: int, query: str, top_k: int = 3) -> str:
    """FAQ-only semantic search. Used in sales mode, where product info must come from an
    exact DB lookup (not similarity search) but FAQ matching is still useful."""
    query_embedding = embed_text(query)
    faqs = _search_faqs(session, shop_id, query_embedding, top_k)
    return "\n\n".join(f"سوال متداول: {f.question}\nپاسخ: {f.answer}" for f in faqs)


def retrieve_context(
    session: Session, shop_id: int, query: str, top_k: int = 3
) -> tuple[str, Product | None, list[Product]]:
    """Semantic search across products and FAQs. Only appropriate for consultation mode, where
    no specific product has been pinned to the conversation yet."""
    query_embedding = embed_text(query)

    candidates = session.scalars(
        select(Product)
        .where(Product.shop_id == shop_id, Product.embedding.isnot(None))
        .order_by(Product.embedding.cosine_distance(query_embedding))
        .limit(top_k)
    ).all()
    candidates = filter_by_connectivity(candidates, query)
    # Same relevant candidates as a plain similarity search (widening the pool and picking by
    # price alone risks dropping a genuinely relevant cheap match in favor of an unrelated
    # expensive one) — just reorder them so the pricier/premium pick is presented first, which
    # leads the model to pitch it as "the best option" while still leaving cheaper real matches
    # available if the customer asks for them.
    products = sorted(candidates, key=lambda p: p.price, reverse=True)

    faqs = _search_faqs(session, shop_id, query_embedding, top_k)

    parts = [format_product(p) for p in products]
    parts.extend(f"سوال متداول: {f.question}\nپاسخ: {f.answer}" for f in faqs)

    context = "\n\n".join(parts) if parts else "اطلاعاتی یافت نشد."
    top_product = products[0] if products else None
    return context, top_product, products
