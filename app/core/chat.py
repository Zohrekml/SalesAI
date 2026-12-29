import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.llm import complete
from app.ai.prompts import build_welcome_prompt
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


@dataclass(frozen=True)
class TurnResult:
    """Channel-neutral outcome of one turn. Channels only render these fields; none of them
    depend on Telegram message objects or on how the reply is eventually delivered."""

    text: str
    conversation_id: int
    mode: str
    stage: str
    suggested_product_ids: list[int] = field(default_factory=list)


def _record_usage(
    session: Session,
    shop: Shop,
    conversation: Conversation,
    identity: ChannelIdentity | None,
    kind: str,
    usage: UsageMeter,
) -> None:
    session.add(
        UsageRecord(
            shop_id=shop.id,
            conversation_id=conversation.id,
            channel=identity.channel if identity is not None else None,
            kind=kind,
            model=usage.model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
        )
    )


class ChatService:
    """Single entry point for every channel: resolves who the visitor is, opens conversations,
    and runs turns. Telegram handlers and the web widget both go through here."""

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
    def find_active(
        cls, session: Session, channel: ChannelType, external_id: str
    ) -> tuple[ChannelIdentity, Conversation] | None:
        """Latest conversation for this person on this channel, across shops. Used by channels
        that do not send a shop on every message (e.g. a Telegram chat already in progress)."""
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
        return (row[0], row[1]) if row is not None else None

    @classmethod
    def current_conversation(
        cls, session: Session, identity: ChannelIdentity
    ) -> Conversation | None:
        return session.scalar(
            select(Conversation)
            .where(Conversation.channel_identity_id == identity.id)
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            .limit(1)
        )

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
                int(identity.external_id) if identity.channel == ChannelType.telegram else None
            ),
            mode=mode,
            product_id=product.id if product else None,
        )
        session.add(conversation)
        session.flush()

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
        _record_usage(session, shop, conversation, identity, "welcome", usage)
        session.commit()

        RedisStateStore.set(shop.id, conversation.id, state)

        return TurnResult(
            text=intro,
            conversation_id=conversation.id,
            mode=orchestrator_mode,
            stage="browsing",
        )

    @classmethod
    def send(
        cls, session: Session, conversation: Conversation, shop: Shop, user_text: str
    ) -> TurnResult:
        identity = (
            session.get(ChannelIdentity, conversation.channel_identity_id)
            if getattr(conversation, "channel_identity_id", None) is not None
            else None
        )
        channel = identity.channel if identity is not None else None
        # Reserve the quota slot before the LLM call; the placeholder row then commits together
        # with the messages/state so a turn is either fully recorded or not counted at all.
        reservation = Admission.reserve_turn(session, shop, conversation.id, channel)
        try:
            with meter() as usage:
                reply = run_turn(session, conversation, shop, user_text)
        except Exception:
            Admission.release_turn(session, reservation)
            raise

        reservation.model = usage.model
        reservation.prompt_tokens = usage.prompt_tokens
        reservation.completion_tokens = usage.completion_tokens
        session.add(reservation)
        session.commit()

        state = conversation.state or {}
        return TurnResult(
            text=reply,
            conversation_id=conversation.id,
            mode=state.get("mode", "explore"),
            stage=state.get("stage", "browsing"),
            suggested_product_ids=list(state.get("last_suggested_product_ids") or []),
        )
