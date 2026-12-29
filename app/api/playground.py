import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop
from app.api.streaming import stream_chat_events
from app.config import settings
from app.core.chat import DEFAULT_WELCOME, ChatService
from app.core.quota import QuotaExceeded
from app.db.base import SessionLocal, get_session
from app.db.models import Conversation, Message, MessageRole, Product, Shop

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/playground", tags=["playground"])


class PlaygroundMessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=settings.max_message_chars)


class PlaygroundSessionOut(BaseModel):
    conversation_id: int
    message: str
    mode: str
    stage: str


class PlaygroundProduct(BaseModel):
    id: int
    title: str
    price: float
    category: str
    image_url: str | None
    purchase_url: str


class PlaygroundUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    embedding_tokens: int
    cost_toman: float


class PlaygroundTurnOut(BaseModel):
    conversation_id: int
    message: str
    mode: str
    stage: str
    products: list[PlaygroundProduct]
    state: dict
    usage: PlaygroundUsage


def _rate_limit(exc: QuotaExceeded) -> HTTPException:
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
    return HTTPException(status_code=429, detail=exc.detail, headers=headers)


def _last_assistant_message(db: Session, conversation_id: int) -> str | None:
    message = db.scalar(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == MessageRole.assistant,
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )
    return message.content if message else None


def _products(db: Session, shop_id: int, product_ids: list[int]) -> list[PlaygroundProduct]:
    if not product_ids:
        return []
    rows = db.scalars(
        select(Product).where(Product.shop_id == shop_id, Product.id.in_(product_ids))
    ).all()
    by_id = {product.id: product for product in rows}
    return [
        PlaygroundProduct(
            id=product.id,
            title=product.title,
            price=float(product.price),
            category=product.category,
            image_url=product.image_url,
            purchase_url=product.purchase_url,
        )
        for product in (by_id.get(product_id) for product_id in product_ids)
        if product is not None
    ]


def _start(shop: Shop, db: Session) -> PlaygroundSessionOut:
    identity = ChatService.get_playground_identity(db, shop)
    try:
        turn = ChatService.start(db, identity, shop, None)
    except QuotaExceeded as exc:
        raise _rate_limit(exc) from None
    return PlaygroundSessionOut(
        conversation_id=turn.conversation_id, message=turn.text, mode=turn.mode, stage=turn.stage
    )


@router.get("/session", response_model=PlaygroundSessionOut)
def playground_session(
    shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)
):
    identity = ChatService.get_playground_identity(db, shop)
    conversation = ChatService.current_conversation(db, identity)
    if conversation is None:
        return _start(shop, db)
    return PlaygroundSessionOut(
        conversation_id=conversation.id,
        message=_last_assistant_message(db, conversation.id)
        or shop.welcome_message
        or DEFAULT_WELCOME,
        mode=(conversation.state or {}).get("mode", "explore"),
        stage=(conversation.state or {}).get("stage", "browsing"),
    )


@router.post("/reset", response_model=PlaygroundSessionOut)
def reset_session(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    return _start(shop, db)


@router.post("/message", response_model=PlaygroundTurnOut)
def send_message(
    payload: PlaygroundMessageIn,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="پیام خالی است")

    identity = ChatService.get_playground_identity(db, shop)
    conversation = ChatService.current_conversation(db, identity)
    if conversation is None:
        start = _start(shop, db)
        conversation = db.get(Conversation, start.conversation_id)
        if conversation is None:
            raise HTTPException(status_code=500, detail="گفتگوی آزمایشگاه ساخته نشد")

    try:
        turn = ChatService.send(db, conversation, shop, text, skip_rate=True)
    except QuotaExceeded as exc:
        raise _rate_limit(exc) from None
    except Exception:
        logger.exception("playground turn failed for shop %s", shop.id)
        raise HTTPException(
            status_code=503,
            detail="سرویس پاسخ‌گویی موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید.",
        ) from None

    return PlaygroundTurnOut(
        conversation_id=turn.conversation_id,
        message=turn.text,
        mode=turn.mode,
        stage=turn.stage,
        products=_products(db, shop.id, turn.suggested_product_ids),
        state=turn.state,
        usage=PlaygroundUsage(
            prompt_tokens=turn.prompt_tokens,
            completion_tokens=turn.completion_tokens,
            embedding_tokens=turn.embedding_tokens,
            cost_toman=round(turn.cost_toman, 2),
        ),
    )


@router.post("/stream")
def stream_message(
    payload: PlaygroundMessageIn,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    """SSE variant of /message for the playground: `delta` events as the reply streams, then
    `done` with the same payload as /message (state, products, usage) or `error`."""
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="پیام خالی است")

    identity = ChatService.get_playground_identity(db, shop)
    conversation = ChatService.current_conversation(db, identity)
    if conversation is None:
        start = _start(shop, db)
        conversation = db.get(Conversation, start.conversation_id)
        if conversation is None:
            raise HTTPException(status_code=500, detail="گفتگوی آزمایشگاه ساخته نشد")

    shop_id = shop.id
    conversation_id = conversation.id

    def producer(on_delta):
        worker_db = SessionLocal()
        try:
            worker_shop = worker_db.get(Shop, shop_id)
            worker_conversation = worker_db.get(Conversation, conversation_id)
            if worker_shop is None or worker_conversation is None:
                raise RuntimeError("playground conversation disappeared before streaming")
            turn = ChatService.send(
                worker_db,
                worker_conversation,
                worker_shop,
                text,
                skip_rate=True,
                on_delta=on_delta,
            )
            products = _products(worker_db, shop_id, turn.suggested_product_ids)
            return {
                "conversation_id": turn.conversation_id,
                "message": turn.text,
                "mode": turn.mode,
                "stage": turn.stage,
                "products": [product.model_dump() for product in products],
                "state": turn.state,
                "usage": {
                    "prompt_tokens": turn.prompt_tokens,
                    "completion_tokens": turn.completion_tokens,
                    "embedding_tokens": turn.embedding_tokens,
                    "cost_toman": round(turn.cost_toman, 2),
                },
            }
        finally:
            worker_db.close()

    headers = {
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    }
    return StreamingResponse(
        stream_chat_events(producer, log_context=f"playground shop {shop_id}"),
        media_type="text/event-stream",
        headers=headers,
    )
