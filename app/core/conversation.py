from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import retrieve_context, retrieve_faq_context
from app.ai.llm import chat_completion
from app.ai.prompts import build_consultation_prompt, build_sales_prompt
from app.config import settings
from app.core.catalog import (
    filter_by_connectivity,
    find_pitched_product,
    find_product_by_keyword,
    format_product,
    list_categories,
    list_products_by_ids,
    list_similar_products,
)
from app.db.models import (
    Conversation,
    ConversationMode,
    Event,
    EventType,
    Message,
    MessageRole,
    Product,
    Shop,
)

PURCHASE_TOKEN = "[PURCHASE_LINK]"
HISTORY_LIMIT = 12

COMMIT_DEMONSTRATIVE_KEYWORDS = ("همین", "همینو", "این یکی")
COMMIT_INTENT_KEYWORDS = ("می‌خوام", "میخوام", "می‌خرم", "میخرم", "بخرم", "میگیرم", "می‌گیرم", "بدید")


def _is_commitment_intent(text: str) -> bool:
    has_demonstrative = any(k in text for k in COMMIT_DEMONSTRATIVE_KEYWORDS)
    has_intent = any(k in text for k in COMMIT_INTENT_KEYWORDS)
    return has_demonstrative and has_intent


def _build_shop_context(shop: Shop) -> str:
    parts = []
    if shop.description:
        parts.append(f"درباره کسب‌وکار: {shop.description}")
    if shop.specialties:
        parts.append(f"تخصص‌های این بات: {'، '.join(shop.specialties)}")
    if shop.support_info:
        parts.append(f"اطلاعات پشتیبانی: {shop.support_info}")
    if shop.communication_rules:
        parts.append(f"قوانین ارتباطی سفارشی که باید رعایت کنی: {shop.communication_rules}")
    return "\n".join(parts)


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

    shop_context = _build_shop_context(shop)
    if product:
        session.add(
            Event(
                shop_id=shop.id,
                conversation_id=conversation.id,
                type=EventType.product_view,
                metadata_={"product_id": product.id},
            )
        )
        context = format_product(product)
        system_prompt = build_sales_prompt(
            shop.name, shop.tone_style, product.title, context, shop_context
        )
        intro = chat_completion(
            system_prompt, [], "یک پیام معرفی کوتاه و متقاعدکننده برای این محصول به مشتری بده."
        )
        intro = _replace_purchase_token(session, shop, conversation, product, intro)
    elif shop.welcome_message:
        intro = shop.welcome_message
    else:
        categories = list_categories(session, shop.id)
        system_prompt = build_consultation_prompt(
            shop.name, shop.tone_style, "هنوز اطلاعاتی واکشی نشده.", shop_context, categories
        )
        intro = chat_completion(
            system_prompt, [], "به مشتری خوش‌آمد بگو و با یک سوال کوتاه نیازش را بپرس."
        )

    session.add(Message(conversation_id=conversation.id, role=MessageRole.assistant, content=intro))
    session.commit()
    return conversation, intro


def handle_user_message(
    session: Session, conversation: Conversation, shop: Shop, user_text: str
) -> str:
    history_rows = session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(HISTORY_LIMIT)
    ).all()
    history = [{"role": m.role.value, "content": m.content} for m in reversed(history_rows)]

    session.add(Message(conversation_id=conversation.id, role=MessageRole.user, content=user_text))

    if (
        conversation.mode == ConversationMode.consultation
        and _is_commitment_intent(user_text)
        and conversation.state.get("last_product_id")
    ):
        conversation.mode = ConversationMode.sales
        conversation.product_id = conversation.state["last_product_id"]

    shop_context = _build_shop_context(shop)
    if conversation.mode == ConversationMode.sales:
        # Exact mode: a specific product is pinned to this conversation, so fetch it directly
        # from the DB instead of similarity search — guarantees live price/stock and avoids the
        # confirmation message ("همینو می‌خوام") itself being embedded and matched to the wrong product.
        product = session.get(Product, conversation.product_id)
        faq_context = retrieve_faq_context(session, shop.id, user_text)
        context = format_product(product)
        siblings = filter_by_connectivity(list_similar_products(session, shop.id, product), user_text)
        if siblings:
            sibling_lines = "\n".join(f"- {p.title}: {int(p.price):,} تومان" for p in siblings)
            context += f"\n\nمحصولات دیگر در همین دسته‌بندی:\n{sibling_lines}"
        if faq_context:
            context = f"{context}\n\n{faq_context}"
        system_prompt = build_sales_prompt(
            shop.name, shop.tone_style, product.title, context, shop_context
        )
        candidates = [product]
    else:
        recent_ids = conversation.state.get("recent_product_ids") or []
        recent_products = list_products_by_ids(session, shop.id, recent_ids)

        # Always resolve against the full catalog: find_named_product already ignores words
        # shared by several products, so a generic word like "هدفون" won't falsely look unique
        # just because only one of the *recently shown* items happens to contain it.
        named_product = find_product_by_keyword(session, shop.id, user_text)

        if named_product is not None:
            # The customer named a product directly — pin the context to just that product
            # instead of an embedding-similarity context that could pull in a related-but-wrong
            # neighbor (e.g. "هدفون" vs. "ایرپاد"), so the reply can only talk about this one.
            # Siblings from the same category are still listed (with price) so the bot can
            # honestly answer "do you have another one like this?" and compare prices correctly,
            # instead of staying silent, drifting onto an unrelated product, or guessing prices.
            top_product = named_product
            siblings = filter_by_connectivity(
                list_similar_products(session, shop.id, named_product), user_text
            )
            context = format_product(named_product)
            if siblings:
                sibling_lines = "\n".join(
                    f"- {p.title}: {int(p.price):,} تومان" for p in siblings
                )
                context += f"\n\nمحصولات مشابه دیگر:\n{sibling_lines}"
            else:
                context += "\n\n(محصول مشابه دیگری موجود نیست.)"
            faq_context = retrieve_faq_context(session, shop.id, user_text)
            if faq_context:
                context = f"{context}\n\n{faq_context}"
            # Keep the siblings in the candidate set too (not just the pinned product) so a
            # follow-up like "ارزون‌تر نداری؟" still has real alternatives to compare against
            # next turn, instead of being stuck with only the one just named.
            new_recent_ids = [named_product.id] + [p.id for p in siblings]
            candidates = [named_product]
        else:
            # Always run a fresh search on the current message instead of freezing onto
            # whatever was recommended earlier — a generic question with no named product still
            # describes the customer's *current* need, and reusing the very first search's
            # results forever made every later turn repeat the same 2-3 products regardless of
            # what was actually asked.
            context, top_product, products = retrieve_context(session, shop.id, user_text)
            # Still keep whatever was already on the table (e.g. for "کدوم ارزون‌تره؟" after the
            # bot suggested a few) available for comparison with real prices/specs, without
            # letting it replace the fresh search. Re-checked against the current message's
            # wired/wireless preference too, in case it shifted since those were first shown.
            filtered_recent = filter_by_connectivity(recent_products, user_text)
            extra_recent = [p for p in filtered_recent if p.id not in {p2.id for p2 in products}]
            if extra_recent:
                context += "\n\n" + "\n\n".join(format_product(p) for p in extra_recent)
            if top_product is None and extra_recent:
                existing_last_id = conversation.state.get("last_product_id")
                top_product = next(
                    (p for p in extra_recent if p.id == existing_last_id), extra_recent[0]
                )
            new_recent_ids = [p.id for p in products] + [p.id for p in extra_recent]
            candidates = products + extra_recent

        ask_budget = not conversation.state.get("budget_prompted")
        categories = list_categories(session, shop.id)
        system_prompt = build_consultation_prompt(
            shop.name, shop.tone_style, context, shop_context, categories, ask_budget=ask_budget
        )

    reply = chat_completion(system_prompt, history, user_text)

    if conversation.mode == ConversationMode.consultation:
        # Several candidates may have been handed to the model (e.g. 3 headphones); figure out
        # which one its reply actually pitched instead of always defaulting to the closest
        # semantic match, so the purchase link and "همینو می‌خوام" pinning point at the right item.
        if len(candidates) > 1:
            pitched = find_pitched_product(candidates, reply)
            if pitched is not None:
                top_product = pitched

        product = top_product
        state_updates = {"budget_prompted": True, "recent_product_ids": new_recent_ids}
        if top_product is not None:
            if conversation.state.get("last_product_id") != top_product.id:
                session.add(
                    Event(
                        shop_id=shop.id,
                        conversation_id=conversation.id,
                        type=EventType.product_view,
                        metadata_={"product_id": top_product.id},
                    )
                )
            state_updates["last_product_id"] = top_product.id
        conversation.state = {**conversation.state, **state_updates}

    reply = _replace_purchase_token(session, shop, conversation, product, reply)

    session.add(Message(conversation_id=conversation.id, role=MessageRole.assistant, content=reply))
    session.commit()
    return reply


def _replace_purchase_token(
    session: Session, shop: Shop, conversation: Conversation, product: Product | None, text: str
) -> str:
    if PURCHASE_TOKEN not in text:
        return text
    if product is None:
        return text.replace(PURCHASE_TOKEN, "").strip()

    event = Event(
        shop_id=shop.id,
        conversation_id=conversation.id,
        type=EventType.purchase_click,
        metadata_={"product_id": product.id, "clicked": False},
        redirect_url=product.purchase_url,
    )
    session.add(event)
    session.flush()
    tracking_url = f"{settings.public_base_url}/r/{event.id}"
    return text.replace(PURCHASE_TOKEN, tracking_url)
