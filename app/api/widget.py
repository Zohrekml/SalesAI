import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.streaming import stream_chat_events
from app.config import settings
from app.core.chat import DEFAULT_WELCOME, ChatService
from app.core.checkout import sign_checkout
from app.core.quota import QuotaExceeded
from app.core.widget_settings import (
    DEFAULT_WIDGET_COLOR,
    DEFAULT_WIDGET_POSITION,
    starter_messages_for_widget,
    widget_settings_from_config,
)
from app.core.visitor import (
    COOKIE_MAX_AGE,
    cookie_name,
    new_visitor_id,
    sign_visitor_id,
    verify_visitor_id,
)
from app.db.base import SessionLocal, get_session
from app.db.models import (
    ChannelIdentity,
    ChannelType,
    Conversation,
    Message,
    MessageRole,
    Product,
    Shop,
    ShopChannel,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/widget", tags=["widget"])

VISITOR_HEADER = "X-Visitor-Token"

# Single-process guard against double clicks, on top of the shared per-shop Redis rate limit in
# Admission. Entries older than the pruning window are dropped so the dict stays bounded.
_last_turn_at: dict[tuple[int, int], float] = {}
_COOLDOWN_PRUNE_THRESHOLD = 5000
_COOLDOWN_STALE_SECONDS = 300.0


class ProductCard(BaseModel):
    id: int
    title: str
    price: float
    category: str
    image_url: str | None
    purchase_url: str
    checkout_url: str


class SessionOut(BaseModel):
    shop_name: str
    logo_url: str | None
    conversation_id: int
    message: str
    mode: str
    stage: str
    visitor_token: str
    max_message_chars: int
    widget_color: str = DEFAULT_WIDGET_COLOR
    starter_messages: list[str] = []


class WidgetConfigOut(BaseModel):
    """Public appearance config fetched by widget.js on the host website (launcher color and
    position) before the iframe is opened."""

    shop_name: str
    logo_url: str | None
    widget_color: str = DEFAULT_WIDGET_COLOR
    widget_position: str = DEFAULT_WIDGET_POSITION


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=settings.max_message_chars)


class MessageOut(BaseModel):
    conversation_id: int
    message: str
    mode: str
    stage: str
    products: list[ProductCard]
    visitor_token: str


def _get_shop(db: Session, slug: str) -> Shop:
    shop = db.scalar(select(Shop).where(Shop.slug == slug))
    if shop is None:
        raise HTTPException(status_code=404, detail="فروشگاه پیدا نشد")

    channel = db.scalar(
        select(ShopChannel).where(
            ShopChannel.shop_id == shop.id, ShopChannel.channel == ChannelType.web
        )
    )
    if channel is not None and not channel.is_active:
        raise HTTPException(status_code=403, detail="ویجت این فروشگاه غیرفعال است")
    return shop


def _web_channel(db: Session, shop_id: int) -> ShopChannel | None:
    return db.scalar(
        select(ShopChannel).where(
            ShopChannel.shop_id == shop_id, ShopChannel.channel == ChannelType.web
        )
    )


def _widget_extras(shop: Shop, channel: ShopChannel | None) -> tuple[str, list[str]]:
    color, _position = widget_settings_from_config(channel.config if channel else None)
    return color, starter_messages_for_widget(shop.starter_messages)


def _resolve_visitor(
    request: Request, response: Response, shop: Shop, db: Session
) -> tuple[ChannelIdentity, str]:
    """Identifies the visitor from the signed token sent by the widget (header first, then the
    cookie) or mints a new one. The header lets the embedded iframe keep its identity even when
    the browser blocks third-party cookies (Safari ITP, private windows, etc.)."""
    header_token = request.headers.get(VISITOR_HEADER)
    cookie_token = request.cookies.get(cookie_name(shop.id))
    visitor_id = verify_visitor_id(header_token, settings.jwt_secret_key, shop.id)
    if visitor_id is None:
        visitor_id = verify_visitor_id(cookie_token, settings.jwt_secret_key, shop.id)
    if visitor_id is None:
        visitor_id = new_visitor_id()

    token = sign_visitor_id(visitor_id, settings.jwt_secret_key, shop.id)
    secure = settings.public_base_url.startswith("https")
    response.set_cookie(
        cookie_name(shop.id),
        token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="none" if secure else "lax",
        secure=secure,
        path="/",
    )
    identity = ChatService.get_or_create_identity(db, shop, ChannelType.web, visitor_id)
    return identity, token


def _error_with_cookie(
    response: Response,
    status_code: int,
    detail: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Returns a JSON error that still carries the Set-Cookie header set on the injected
    response; raising HTTPException would silently drop it and make a brand-new visitor lose
    their identity on every failed request."""
    out = JSONResponse({"detail": detail}, status_code=status_code, headers=headers)
    cookie = response.headers.get("set-cookie")
    if cookie:
        out.headers.append("set-cookie", cookie)
    return out


def _quota_response(response: Response, exc: QuotaExceeded) -> JSONResponse:
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
    return _error_with_cookie(response, 429, exc.detail, headers=headers)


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


def _product_cards(
    db: Session, shop_id: int, product_ids: list[int], conversation_id: int
) -> list[ProductCard]:
    if not product_ids:
        return []
    products = db.scalars(
        select(Product).where(Product.shop_id == shop_id, Product.id.in_(product_ids))
    ).all()
    by_id = {product.id: product for product in products}
    base_url = settings.public_base_url.rstrip("/")
    cards: list[ProductCard] = []
    for product_id in product_ids:
        product = by_id.get(product_id)
        if product is None:
            continue
        token = sign_checkout(product.id, conversation_id, settings.jwt_secret_key)
        cards.append(
            ProductCard(
                id=product.id,
                title=product.title,
                price=float(product.price),
                category=product.category,
                image_url=product.image_url,
                purchase_url=product.purchase_url,
                checkout_url=f"{base_url}/r/p/{product.id}?c={conversation_id}&t={token}",
            )
        )
    return cards


@router.get("/{shop_slug}/config", response_model=WidgetConfigOut)
def widget_config(shop_slug: str, db: Session = Depends(get_session)):
    shop = _get_shop(db, shop_slug)
    channel = _web_channel(db, shop.id)
    color, position = widget_settings_from_config(channel.config if channel else None)
    return WidgetConfigOut(
        shop_name=shop.name,
        logo_url=shop.logo_url,
        widget_color=color,
        widget_position=position,
    )


@router.get("/{shop_slug}/session", response_model=SessionOut)
def open_session(
    shop_slug: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
):
    shop = _get_shop(db, shop_slug)
    identity, visitor_token = _resolve_visitor(request, response, shop, db)
    color, starter_messages = _widget_extras(shop, _web_channel(db, shop.id))

    conversation = ChatService.current_conversation(db, identity)
    if conversation is None:
        try:
            turn = ChatService.start(db, identity, shop, None)
        except QuotaExceeded as exc:
            return _quota_response(response, exc)
        return SessionOut(
            shop_name=shop.name,
            logo_url=shop.logo_url,
            conversation_id=turn.conversation_id,
            message=turn.text,
            mode=turn.mode,
            stage=turn.stage,
            visitor_token=visitor_token,
            max_message_chars=settings.max_message_chars,
            widget_color=color,
            starter_messages=starter_messages,
        )

    return SessionOut(
        shop_name=shop.name,
        logo_url=shop.logo_url,
        conversation_id=conversation.id,
        message=_last_assistant_message(db, conversation.id) or shop.welcome_message or DEFAULT_WELCOME,
        mode=(conversation.state or {}).get("mode", "explore"),
        stage=(conversation.state or {}).get("stage", "browsing"),
        visitor_token=visitor_token,
        max_message_chars=settings.max_message_chars,
        widget_color=color,
        starter_messages=starter_messages,
    )


@router.post("/{shop_slug}/new", response_model=SessionOut)
def new_conversation(
    shop_slug: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
):
    """Starts a fresh conversation for the current visitor (header "new chat" button) and
    returns the same payload as /session, including the new welcome message."""
    shop = _get_shop(db, shop_slug)
    identity, visitor_token = _resolve_visitor(request, response, shop, db)
    try:
        turn = ChatService.start(db, identity, shop, None)
    except QuotaExceeded as exc:
        return _quota_response(response, exc)
    color, starter_messages = _widget_extras(shop, _web_channel(db, shop.id))
    return SessionOut(
        shop_name=shop.name,
        logo_url=shop.logo_url,
        conversation_id=turn.conversation_id,
        message=turn.text,
        mode=turn.mode,
        stage=turn.stage,
        visitor_token=visitor_token,
        max_message_chars=settings.max_message_chars,
        widget_color=color,
        starter_messages=starter_messages,
    )


@router.post("/{shop_slug}/message", response_model=MessageOut)
def send_message(
    shop_slug: str,
    payload: MessageIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
):
    shop = _get_shop(db, shop_slug)
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="پیام خالی است")

    identity, visitor_token = _resolve_visitor(request, response, shop, db)
    conversation = ChatService.current_conversation(db, identity)
    if conversation is None:
        return _error_with_cookie(
            response, 409, "نشست منقضی شده است؛ لطفاً صفحه را دوباره باز کنید."
        )

    key = (shop.id, identity.id)
    now = time.monotonic()
    cooldown = settings.message_cooldown_seconds
    if now - _last_turn_at.get(key, 0.0) < cooldown:
        return _error_with_cookie(response, 429, "لطفاً کمی آرام‌تر پیام بفرستید.")
    if len(_last_turn_at) > _COOLDOWN_PRUNE_THRESHOLD:
        cutoff = now - _COOLDOWN_STALE_SECONDS
        for stale_key in [k for k, ts in _last_turn_at.items() if ts < cutoff]:
            _last_turn_at.pop(stale_key, None)
    _last_turn_at[key] = now

    try:
        turn = ChatService.send(db, conversation, shop, text)
    except QuotaExceeded as exc:
        # A rejected/failed turn should not lock the visitor out of an immediate retry.
        _last_turn_at.pop(key, None)
        return _quota_response(response, exc)
    except Exception:
        _last_turn_at.pop(key, None)
        logger.exception("widget turn failed for shop %s", shop.id)
        return _error_with_cookie(
            response, 503, "سرویس پاسخ‌گویی موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید."
        )

    return MessageOut(
        conversation_id=turn.conversation_id,
        message=turn.text,
        mode=turn.mode,
        stage=turn.stage,
        products=_product_cards(db, shop.id, turn.suggested_product_ids, turn.conversation_id),
        visitor_token=visitor_token,
    )


@router.post("/{shop_slug}/stream")
def stream_message(
    shop_slug: str,
    payload: MessageIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
):
    """SSE variant of /message: `delta` events for answer tokens, then `done` with the same
    payload as /message (products, conversation_id, usage, visitor_token) or `error`.
    Validation errors that can be detected before any model call still return JSON errors."""
    shop = _get_shop(db, shop_slug)
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="پیام خالی است")

    identity, visitor_token = _resolve_visitor(request, response, shop, db)
    conversation = ChatService.current_conversation(db, identity)
    if conversation is None:
        return _error_with_cookie(
            response, 409, "نشست منقضی شده است؛ لطفاً صفحه را دوباره باز کنید."
        )

    key = (shop.id, identity.id)
    now = time.monotonic()
    cooldown = settings.message_cooldown_seconds
    if now - _last_turn_at.get(key, 0.0) < cooldown:
        return _error_with_cookie(response, 429, "لطفاً کمی آرام‌تر پیام بفرستید.")
    if len(_last_turn_at) > _COOLDOWN_PRUNE_THRESHOLD:
        cutoff = now - _COOLDOWN_STALE_SECONDS
        for stale_key in [k for k, ts in _last_turn_at.items() if ts < cutoff]:
            _last_turn_at.pop(stale_key, None)
    _last_turn_at[key] = now

    shop_id = shop.id
    conversation_id = conversation.id

    def producer(on_delta):
        worker_db = SessionLocal()
        try:
            worker_shop = worker_db.get(Shop, shop_id)
            worker_conversation = worker_db.get(Conversation, conversation_id)
            if worker_shop is None or worker_conversation is None:
                raise RuntimeError("shop or conversation disappeared before streaming")
            try:
                turn = ChatService.send(
                    worker_db, worker_conversation, worker_shop, text, on_delta=on_delta
                )
            except Exception:
                _last_turn_at.pop(key, None)
                raise
            cards = _product_cards(
                worker_db, shop_id, turn.suggested_product_ids, turn.conversation_id
            )
            return {
                "conversation_id": turn.conversation_id,
                "message": turn.text,
                "mode": turn.mode,
                "stage": turn.stage,
                "products": [card.model_dump() for card in cards],
                "visitor_token": visitor_token,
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
    cookie_header = response.headers.get("set-cookie")
    if cookie_header:
        headers["Set-Cookie"] = cookie_header
    return StreamingResponse(
        stream_chat_events(producer, log_context=f"widget shop {shop_id}"),
        media_type="text/event-stream",
        headers=headers,
    )
