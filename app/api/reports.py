from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop
from app.core.chat import PLAYGROUND_VISITOR_ID
from app.db.base import get_session
from app.db.models import ChannelIdentity, Conversation, Event, EventType, Message, Product, Shop

router = APIRouter(prefix="/api/reports", tags=["reports"])


class ProductStats(BaseModel):
    product_id: int
    title: str
    views: int
    purchase_clicks: int


class ConversationSummary(BaseModel):
    id: int
    mode: str
    channel: str
    telegram_user_id: int | None
    created_at: str
    message_count: int


class ReportSummary(BaseModel):
    event_counts: dict[str, int]
    products: list[ProductStats]
    recent_conversations: list[ConversationSummary]


@router.get("/summary", response_model=ReportSummary)
def get_summary(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    products = db.scalars(select(Product).where(Product.shop_id == shop.id)).all()
    # The owner's playground conversations must never inflate customer analytics.
    playground_ids = (
        select(Conversation.id)
        .join(ChannelIdentity, Conversation.channel_identity_id == ChannelIdentity.id)
        .where(
            ChannelIdentity.shop_id == shop.id,
            ChannelIdentity.external_id == PLAYGROUND_VISITOR_ID,
        )
    )
    events = db.scalars(
        select(Event).where(
            Event.shop_id == shop.id,
            Event.type.in_([EventType.product_view, EventType.faq_asked, EventType.purchase_click]),
            or_(
                Event.conversation_id.is_(None),
                Event.conversation_id.notin_(playground_ids),
            ),
        )
    ).all()

    event_counts: dict[str, int] = defaultdict(int)
    views: dict[int, int] = defaultdict(int)
    clicks: dict[int, int] = defaultdict(int)
    for e in events:
        if e.type == EventType.product_view:
            event_counts[EventType.product_view.value] += 1
            pid = (e.metadata_ or {}).get("product_id")
            if pid is not None:
                views[pid] += 1
        elif e.type == EventType.faq_asked:
            event_counts[EventType.faq_asked.value] += 1
        elif e.type == EventType.purchase_click and (e.metadata_ or {}).get("clicked"):
            event_counts[EventType.purchase_click.value] += 1
            pid = (e.metadata_ or {}).get("product_id")
            if pid is not None:
                clicks[pid] += 1

    product_stats = [
        ProductStats(
            product_id=p.id, title=p.title, views=views.get(p.id, 0), purchase_clicks=clicks.get(p.id, 0)
        )
        for p in products
    ]

    conversations = db.scalars(
        select(Conversation)
        .where(Conversation.shop_id == shop.id)
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
        .limit(20)
    ).all()
    recent = []
    for c in conversations:
        count = db.scalar(
            select(func.count()).select_from(Message).where(Message.conversation_id == c.id)
        )
        identity_row = (
            db.execute(
                select(ChannelIdentity.channel, ChannelIdentity.external_id).where(
                    ChannelIdentity.id == c.channel_identity_id
                )
            ).first()
            if c.channel_identity_id is not None
            else None
        )
        if identity_row is not None and identity_row[1] == PLAYGROUND_VISITOR_ID:
            continue
        channel = identity_row[0] if identity_row is not None else None
        recent.append(
            ConversationSummary(
                id=c.id,
                mode=c.mode.value,
                channel=channel.value if channel is not None else "telegram",
                telegram_user_id=c.telegram_user_id,
                created_at=c.created_at.isoformat(),
                message_count=count or 0,
            )
        )

    return ReportSummary(
        event_counts=dict(event_counts), products=product_stats, recent_conversations=recent
    )
