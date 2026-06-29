from sqlalchemy.orm import Session

from app.ai.llm import complete
from app.ai.prompts import build_welcome_prompt
from app.core.catalog import list_categories
from app.core.state_store import RedisStateStore
from app.db.models import Conversation, ConversationMode, Message, MessageRole, Product, Shop
from app.orchestrator.graph import run_turn
from app.orchestrator.state import initial_state


def start_conversation(
    session: Session, shop: Shop, telegram_user_id: int, product: Product | None
) -> tuple[Conversation, str]:
    mode = ConversationMode.sales if product else ConversationMode.consultation
    conversation = Conversation(
        shop_id=shop.id,
        telegram_user_id=telegram_user_id,
        mode=mode,
        product_id=product.id if product else None,
    )
    session.add(conversation)
    session.flush()

    if product:
        system_prompt = build_welcome_prompt(shop)
        intro = complete(
            system_prompt,
            [],
            f"مشتری از طریق لینک محصول «{product.title}» وارد گفتگو شده. یک پیام معرفی کوتاه و "
            "متقاعدکننده برای همین محصول به او بده.",
        )
    elif shop.welcome_message:
        intro = shop.welcome_message
    else:
        categories = list_categories(session, shop.id)
        system_prompt = build_welcome_prompt(shop, categories=categories)
        intro = complete(system_prompt, [], "به مشتری خوش‌آمد بگو و با یک سؤال کوتاه نیازش را بپرس.")

    session.add(Message(conversation_id=conversation.id, role=MessageRole.assistant, content=intro))
    session.commit()

    orchestrator_mode = "product" if product else "explore"
    state = initial_state(shop.id, orchestrator_mode, product.id if product else None)
    RedisStateStore.set(shop.id, telegram_user_id, state)

    return conversation, intro


def handle_user_message(session: Session, conversation: Conversation, shop: Shop, user_text: str) -> str:
    return run_turn(session, conversation, shop, user_text)
