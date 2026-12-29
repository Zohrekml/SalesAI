from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_shop
from app.core.chat import PLAYGROUND_VISITOR_ID
from app.db.base import get_session
from app.db.models import ChannelIdentity, Conversation, Message, Product, Shop

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class ConversationOut(BaseModel):
    id: int
    telegram_user_id: int | None
    channel: str
    mode: str
    product_title: str | None
    message_count: int
    created_at: str


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: str
    content: str
    created_at: str


@router.get("", response_model=list[ConversationOut])
def list_conversations(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    conversations = db.scalars(
        select(Conversation)
        .where(Conversation.shop_id == shop.id)
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
        .limit(100)
    ).all()

    results = []
    for c in conversations:
        message_count = db.scalar(
            select(func.count()).select_from(Message).where(Message.conversation_id == c.id)
        )
        product_title = None
        if c.product_id is not None:
            product_title = db.scalar(select(Product.title).where(Product.id == c.product_id))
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
        results.append(
            ConversationOut(
                id=c.id,
                telegram_user_id=c.telegram_user_id,
                channel=channel.value if channel is not None else "telegram",
                mode=c.mode.value,
                product_title=product_title,
                message_count=message_count or 0,
                created_at=c.created_at.isoformat(),
            )
        )
    return results


@router.get("/{conversation_id}", response_model=list[MessageOut])
def get_conversation_messages(
    conversation_id: int,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.shop_id != shop.id:
        raise HTTPException(status_code=404, detail="مکالمه یافت نشد")
    if conversation.channel_identity_id is not None:
        identity = db.get(ChannelIdentity, conversation.channel_identity_id)
        if identity is not None and identity.external_id == PLAYGROUND_VISITOR_ID:
            raise HTTPException(status_code=404, detail="مکالمه یافت نشد")

    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()
    return [
        MessageOut(role=m.role.value, content=m.content, created_at=m.created_at.isoformat())
        for m in messages
    ]
