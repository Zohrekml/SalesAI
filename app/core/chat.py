import logging
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.llm import complete
from app.ai.pricing import toman_cost
from app.ai.prompts import build_welcome_prompt
from app.ai.streaming import capture_deltas
from app.ai.usage import UsageMeter, meter
from app.core.catalog import list_categories
from app.core.quota import Admission
from app.core.state_store import RedisStateStore
from app.db.models import (
    ChannelIdentity,
    ChannelType,
    Conversation,
    ConversationMode,
    EndUser,
    Message,
    MessageRole,
    Product,
    Shop,
    UsageRecord,
)
from app.orchestrator.graph import run_turn
from app.orchestrator.state import initial_state

logger = logging.getLogger(__name__)
DEFAULT_WELCOME = "سلام! چطور می‌توانم کمکتان کنم؟"
# external_id of the shop owner's playground identity. It lives on the web channel (so no enum
# migration is needed) and is filtered out of customer reports/conversation lists.
PLAYGROUND_VISITOR_ID = "playground"


@dataclass(frozen=True)
class TurnResult:
    """Channel-neutral outcome of one turn. Channels only render these fields; none of them
    depend on Telegram message objects or on how the reply is eventually delivered."""

    text: str
    conversation_id: int
    mode: str
    stage: str
    suggested_product_ids: list[int] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    embedding_tokens: int = 0
    cost_toman: float = 0.0
    state: dict = field(default_factory=dict)


def _record_usage(
    session: Session,
    shop: Shop,
    conversation: Conversation,
    identity: ChannelIdentity | None,
    kind: str,
    usage: UsageMeter,
) -> UsageRecord:
    record = UsageRecord(
        shop_id=shop.id,
        conversation_id=conversation.id,
        channel=identity.channel if identity is not None else None,
        kind=kind,
        model=usage.model,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        embedding_tokens=usage.embedding_tokens,
        cost_toman=toman_cost(
            usage.model, usage.prompt_tokens, usage.completion_tokens, usage.embedding_tokens
        ),
    )
    session.add(record)
    return record


class ChatService:
    """Single entry point for every channel: resolves who the visitor is, opens conversations,
    and runs turns. Telegram handlers, the web widget and the admin playground all go through
    here."""

    @classmethod
    def get_or_create_identity(
        cls,
        session: Session,
        shop: Shop,
        channel: ChannelType,
        external_id: str,
        display_name: str | None = None,
    ) -> ChannelIdentity:
        external_id = str(external_id)
        identity = session.scalar(
            select(ChannelIdentity).where(
                ChannelIdentity.shop_id == shop.id,
                ChannelIdentity.channel == channel,
                ChannelIdentity.external_id == external_id,
            )
        )
        if identity is not None:
            return identity

        try:
            # A savepoint keeps a concurrent first request (same visitor, two tabs/workers)
            # from turning the unique-constraint race into a 500; the loser re-reads the winner.
            with session.begin_nested():
                end_user = EndUser(display_name=display_name)
                session.add(end_user)
                session.flush()

                identity = ChannelIdentity(
                    end_user_id=end_user.id,
                    shop_id=shop.id,
                    channel=channel,
                    external_id=external_id,
                )
                session.add(identity)
                session.flush()
        except IntegrityError:
            identity = session.scalar(
                select(ChannelIdentity).where(
                    ChannelIdentity.shop_id == shop.id,
                    ChannelIdentity.channel == channel,
                    ChannelIdentity.external_id == external_id,
                )
            )
            if identity is None:
                raise
        return identity

    @classmethod
    def get_playground_identity(cls, session: Session, shop: Shop) -> ChannelIdentity:
        return cls.get_or_create_identity(
            session, shop, ChannelType.web, PLAYGROUND_VISITOR_ID, display_name="آزمایشگاه"
        )

    @classmethod
    def find_active(
        cls, session: Session, channel: ChannelType, external_id: str
    ) -> tuple[ChannelIdentity, Conversation] | None:
        """Active conversation for this person on this channel, across shops. Used by channels
        that do not send a shop on every message (e.g. a Telegram chat already in progress):
        the most recently created conversation picks the shop, then that identity's explicitly
        resumed conversation (if any) wins."""
        row = session.execute(
            select(ChannelIdentity, Conversation)
            .join(Conversation, Conversation.channel_identity_id == ChannelIdentity.id)
            .where(
                ChannelIdentity.channel == channel,
                ChannelIdentity.external_id == str(external_id),
            )
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            .limit(1)
        ).first()
        if row is None:
            return None
        identity, latest = row
        active_id = getattr(identity, "active_conversation_id", None)
        if active_id is not None and active_id != latest.id:
            active = session.get(Conversation, active_id)
            if active is not None and active.channel_identity_id == identity.id:
                return identity, active
        return identity, latest

    @classmethod
    def current_conversation(
        cls, session: Session, identity: ChannelIdentity
    ) -> Conversation | None:
        active_id = getattr(identity, "active_conversation_id", None)
        if active_id is not None:
            active = session.get(Conversation, active_id)
            if active is not None and active.channel_identity_id == identity.id:
                return active
        return session.scalar(
            select(Conversation)
            .where(Conversation.channel_identity_id == identity.id)
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            .limit(1)
        )

    @classmethod
    def _rollover(
        cls,
        session: Session,
        shop: Shop,
        identity: ChannelIdentity | None,
        previous: Conversation,
    ) -> Conversation:
        """Starts a fresh conversation (same channel identity, mode and pinned product) once the
        previous one reached its message or cost ceiling. No welcome message is generated; the
        customer's next message simply continues in the new conversation."""
        mode = previous.mode
        conversation = Conversation(
            shop_id=shop.id,
            channel_identity_id=(
                identity.id if identity is not None else previous.channel_identity_id
            ),
            telegram_user_id=previous.telegram_user_id,
            mode=mode,
            product_id=previous.product_id,
        )
        session.add(conversation)
        session.flush()
        orchestrator_mode = (
            "product" if mode in (ConversationMode.sales, "sales") else "explore"
        )
        state = initial_state(shop.id, orchestrator_mode, previous.product_id)
        conversation.state = state
        if identity is not None:
            identity.active_conversation_id = conversation.id
        RedisStateStore.set(shop.id, conversation.id, state)
        return conversation

    @classmethod
    def start(
        cls,
        session: Session,
        identity: ChannelIdentity,
        shop: Shop,
        product: Product | None,
    ) -> TurnResult:
        Admission.check(session, shop, identity)

        mode = ConversationMode.sales if product else ConversationMode.consultation
        conversation = Conversation(
            shop_id=shop.id,
            channel_identity_id=identity.id,
            telegram_user_id=(
                int(identity.external_id)
                if identity.channel in (ChannelType.telegram, ChannelType.bale)
                else None
            ),
            mode=mode,
            product_id=product.id if product else None,
        )
        session.add(conversation)
        session.flush()
        identity.active_conversation_id = conversation.id

        with meter() as usage:
            if product:
                system_prompt = build_welcome_prompt(shop)
                user_message = (
                    f"مشتری از طریق لینک محصول «{product.title}» وارد گفتگو شده. یک پیام معرفی کوتاه و "
                    "متقاعدکننده برای همین محصول به او بده."
                )
                fallback = f"سلام! برای راهنمایی درباره «{product.title}» از من بپرسید."
                try:
                    intro = complete(system_prompt, [], user_message)
                except Exception:
                    logger.exception("product welcome generation failed for shop %s", shop.id)
                    intro = fallback
            elif shop.welcome_message:
                intro = shop.welcome_message
            else:
                categories = list_categories(session, shop.id)
                system_prompt = build_welcome_prompt(shop, categories=categories)
                try:
                    intro = complete(
                        system_prompt,
                        [],
                        "به مشتری خوش‌آمد بگو و با یک سؤال کوتاه نیازش را بپرس.",
                    )
                except Exception:
                    logger.exception("welcome generation failed for shop %s", shop.id)
                    intro = DEFAULT_WELCOME

        orchestrator_mode = "product" if product else "explore"
        state = initial_state(shop.id, orchestrator_mode, product.id if product else None)
        # Persist the initial state in Postgres too: Redis is only a cache and may be cold or
        # restarted, in which case the orchestrator rehydrates from Conversation.state.
        conversation.state = state
        session.add(
            Message(conversation_id=conversation.id, role=MessageRole.assistant, content=intro)
        )
        record = _record_usage(session, shop, conversation, identity, "welcome", usage)
        session.commit()

        RedisStateStore.set(shop.id, conversation.id, state)

        return TurnResult(
            text=intro,
            conversation_id=conversation.id,
            mode=orchestrator_mode,
            stage="browsing",
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            embedding_tokens=usage.embedding_tokens,
            cost_toman=float(record.cost_toman or 0),
            state=dict(state),
        )

    @classmethod
    def send(
        cls,
        session: Session,
        conversation: Conversation,
        shop: Shop,
        user_text: str,
        *,
        skip_rate: bool = False,
        on_delta: Callable[[str], None] | None = None,
    ) -> TurnResult:
        identity = (
            session.get(ChannelIdentity, conversation.channel_identity_id)
            if getattr(conversation, "channel_identity_id", None) is not None
            else None
        )
        channel = identity.channel if identity is not None else None

        # A conversation that hit its turn/cost ceiling is closed and the next message starts a
        # fresh one on the same identity/mode/product, so context stays bounded and cost capped.
        if Admission.conversation_spent(session, conversation.id):
            conversation = cls._rollover(session, shop, identity, conversation)
        elif identity is not None and identity.active_conversation_id != conversation.id:
            identity.active_conversation_id = conversation.id

        # Reserve the quota slot before the LLM call; the placeholder row then commits together
        # with the messages/state so a turn is either fully recorded or not counted at all.
        reservation = Admission.reserve_turn(
            session, shop, conversation.id, channel, skip_rate=skip_rate
        )
        stream_ctx = capture_deltas(on_delta) if on_delta is not None else nullcontext()
        try:
            with meter() as usage:
                with stream_ctx:
                    reply = run_turn(session, conversation, shop, user_text)
        except Exception:
            Admission.release_turn(session, reservation)
            raise

        reservation.model = usage.model
        reservation.prompt_tokens = usage.prompt_tokens
        reservation.completion_tokens = usage.completion_tokens
        reservation.embedding_tokens = usage.embedding_tokens
        reservation.cost_toman = toman_cost(
            usage.model, usage.prompt_tokens, usage.completion_tokens, usage.embedding_tokens
        )
        session.add(reservation)
        session.commit()

        state = conversation.state or {}
        return TurnResult(
            text=reply,
            conversation_id=conversation.id,
            mode=state.get("mode", "explore"),
            stage=state.get("stage", "browsing"),
            suggested_product_ids=list(state.get("last_suggested_product_ids") or []),
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            embedding_tokens=usage.embedding_tokens,
            cost_toman=float(reservation.cost_toman or 0),
            state=dict(state),
        )
