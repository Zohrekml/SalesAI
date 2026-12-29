from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm import client
from app.ai.usage import record_embedding
from app.config import settings
from app.db.models import Faq


def embed_text(text: str) -> list[float]:
    kwargs: dict = {"model": settings.embedding_model, "input": text}
    if settings.embedding_dimensions and settings.embedding_dimensions > 0:
        # The pgvector columns are vector(1536); models like text-embedding-v4 default to 1024
        # and must be asked for 1536 explicitly.
        kwargs["dimensions"] = settings.embedding_dimensions
    response = client.embeddings.create(**kwargs)
    record_embedding(text)
    return response.data[0].embedding


def search_faqs(session: Session, shop_id: int, query: str, top_k: int = 3) -> list[Faq]:
    query_embedding = embed_text(query)
    return session.scalars(
        select(Faq)
        .where(Faq.shop_id == shop_id, Faq.embedding.isnot(None))
        .order_by(Faq.embedding.cosine_distance(query_embedding))
        .limit(top_k)
    ).all()
