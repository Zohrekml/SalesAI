import enum
from datetime import datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

EMBEDDING_DIM = 1536


class ConversationMode(str, enum.Enum):
    sales = "sales"
    consultation = "consultation"


class MessageRole(str, enum.Enum):
    user = "user"
    assistant = "assistant"


class ChannelType(str, enum.Enum):
    telegram = "telegram"
    bale = "bale"
    web = "web"


class EventType(str, enum.Enum):
    product_view = "product_view"
    product_click = "product_click"
    faq_asked = "faq_asked"
    objection_raised = "objection_raised"
    purchase_click = "purchase_click"
    conversation_end = "conversation_end"


class Shop(Base):
    __tablename__ = "shops"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    tone_style: Mapped[str] = mapped_column(Text, default="دوستانه و حرفه‌ای")
    owner_email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    categories: Mapped[list[str]] = mapped_column(JSON, default=list)
    support_info: Mapped[str] = mapped_column(Text, default="")
    welcome_message: Mapped[str] = mapped_column(Text, default="")
    smart_engagement_enabled: Mapped[bool] = mapped_column(default=True)
    starter_messages: Mapped[list[str]] = mapped_column(JSON, default=lambda: ["How can I help you?"])
    specialties: Mapped[list[str]] = mapped_column(JSON, default=list)
    communication_rules: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[str] = mapped_column(String(32), default="free", server_default="free")
    # Short ASCII code used in Telegram deep links (t.me/bot?start=<code>); Telegram only allows
    # A-Z a-z 0-9 _ - in start parameters, while shop slugs can be Persian names.
    telegram_code: Mapped[str | None] = mapped_column(
        String(16), unique=True, nullable=True, index=True
    )
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    products: Mapped[list["Product"]] = relationship(back_populates="shop")
    faqs: Mapped[list["Faq"]] = relationship(back_populates="shop")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("shop_id", "slug", name="uq_products_shop_slug"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    slug: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(128), default="سایر")
    description: Mapped[str] = mapped_column(Text)
    price: Mapped[float] = mapped_column(Numeric(12, 0))
    purchase_url: Mapped[str] = mapped_column(String(512))
    stock: Mapped[int] = mapped_column(Integer, default=0)
    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)

    shop: Mapped[Shop] = relationship(back_populates="products")


class Faq(Base):
    __tablename__ = "faqs"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)

    shop: Mapped[Shop] = relationship(back_populates="faqs")


class EndUser(Base):
    __tablename__ = "end_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class ChannelIdentity(Base):
    """A person's identity on one channel *within one shop* (unique per shop/channel/external_id).
    Each identity currently owns its own EndUser row; the same person visiting another shop or
    channel gets a separate identity, so one shop never sees another shop's rows."""

    __tablename__ = "channel_identities"
    __table_args__ = (
        UniqueConstraint(
            "shop_id", "channel", "external_id", name="uq_channel_identities_shop_channel_external"
        ),
        Index("ix_channel_identities_channel_external", "channel", "external_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    end_user_id: Mapped[int] = mapped_column(ForeignKey("end_users.id"), index=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    channel: Mapped[ChannelType] = mapped_column(Enum(ChannelType))
    external_id: Mapped[str] = mapped_column(String(128))
    # Which conversation the next Telegram message/history "resume" continues. Null = the most
    # recently created conversation for this identity (legacy behaviour).
    active_conversation_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "conversations.id",
            name="fk_channel_identities_active_conversation_id",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class ShopChannel(Base):
    __tablename__ = "shop_channels"
    __table_args__ = (UniqueConstraint("shop_id", "channel", name="uq_shop_channels_shop_channel"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    channel: Mapped[ChannelType] = mapped_column(Enum(ChannelType))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    allowed_origins: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]"
    )
    config: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    channel_identity_id: Mapped[int | None] = mapped_column(
        ForeignKey("channel_identities.id", name="fk_conversations_channel_identity_id"),
        nullable=True,
        index=True,
    )
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    mode: Mapped[ConversationMode] = mapped_column(Enum(ConversationMode))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    messages: Mapped[list["Message"]] = relationship(back_populates="conversation")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[MessageRole] = mapped_column(Enum(MessageRole))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)
    type: Mapped[EventType] = mapped_column(Enum(EventType))
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    redirect_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class UsageRecord(Base):
    """One model-backed event: a customer turn (`kind="turn"`) or a conversation welcome
    (`kind="welcome"`). Only `turn` rows count against the shop's message quota; both kinds
    contribute to token totals. `turn` rows are inserted as a 0-token reservation before the
    LLM call and finalized once the reply is committed, so a turn is either counted (with its
    messages) or removed if it fails."""

    __tablename__ = "usage_records"
    __table_args__ = (Index("ix_usage_records_shop_created", "shop_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    conversation_id: Mapped[int | None] = mapped_column(
        ForeignKey("conversations.id"), nullable=True
    )
    channel: Mapped[ChannelType | None] = mapped_column(Enum(ChannelType), nullable=True)
    kind: Mapped[str] = mapped_column(String(32), default="turn", server_default="turn")
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    embedding_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cost_toman: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0"), server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class PlatformAdmin(Base):
    """Operator of the platform itself (not a shop owner): logs in to the platform panel to
    manage plans, activate/cancel subscriptions and follow up on leads."""

    __tablename__ = "platform_admins"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class Plan(Base):
    """A sellable plan. Prices are per month in Toman; 3/12-month purchases get the plan's
    discount. `max_*` limits of 0 mean unlimited."""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    monthly_price_toman: Mapped[int] = mapped_column(Integer, default=0)
    discount_percent_3: Mapped[int] = mapped_column(Integer, default=0)
    discount_percent_12: Mapped[int] = mapped_column(Integer, default=0)
    monthly_turns: Mapped[int] = mapped_column(Integer, default=0)
    daily_turns: Mapped[int] = mapped_column(Integer, default=0)
    turns_per_minute: Mapped[int] = mapped_column(Integer, default=0)
    max_products: Mapped[int] = mapped_column(Integer, default=0)
    max_faqs: Mapped[int] = mapped_column(Integer, default=0)
    max_broadcasts_per_month: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class Subscription(Base):
    """One activation of a plan for a shop (created by a platform admin after payment). Every
    limit is copied at activation time so later plan edits never change what a shop already
    bought. A subscription is in force while status == "active" and now is within
    [starts_at, ends_at)."""

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    plan_key: Mapped[str] = mapped_column(String(32))
    plan_name: Mapped[str] = mapped_column(String(128))
    months: Mapped[int] = mapped_column(Integer, default=1)
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    monthly_turns: Mapped[int] = mapped_column(Integer)
    daily_turns: Mapped[int] = mapped_column(Integer)
    turns_per_minute: Mapped[int] = mapped_column(Integer)
    max_products: Mapped[int] = mapped_column(Integer, default=0)
    max_faqs: Mapped[int] = mapped_column(Integer, default=0)
    max_broadcasts_per_month: Mapped[int] = mapped_column(Integer, default=0)
    price_toman: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    note: Mapped[str] = mapped_column(Text, default="")
    activated_by_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("platform_admins.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class Lead(Base):
    """A pricing-page request: someone picked a plan and asked to be contacted. Statuses:
    new | contacted | meeting | paid | rejected."""

    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(255))
    mobile: Mapped[str] = mapped_column(String(32))
    shop_name: Mapped[str] = mapped_column(String(255))
    shop_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    plan_key: Mapped[str] = mapped_column(String(32))
    months: Mapped[int] = mapped_column(Integer, default=1)
    quoted_price_toman: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="new", server_default="new")
    admin_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
