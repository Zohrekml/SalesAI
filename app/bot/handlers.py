import logging
import time
from contextvars import ContextVar

from sqlalchemy import select
from telegram import (
    Bot,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import ContextTypes

from app.config import settings
from app.core.catalog import (
    PAGE_SIZE,
    find_named_products,
    format_product,
    list_categories,
    list_products_by_ids,
    list_products_page,
)
from app.core.catalog import CatalogService
from app.core.chat import ChatService
from app.core.plans import effective_plan
from app.core.quota import Admission, QuotaExceeded
from app.db.base import SessionLocal
from app.db.models import (
    ChannelType,
    Conversation,
    ConversationMode,
    Event,
    EventType,
    Faq,
    Message,
    MessageRole,
    Product,
    Shop,
)

logger = logging.getLogger(__name__)

# The same handlers serve both Telegram and Bale. A Bale runner sets this context variable to
# ChannelType.bale before dispatching an update; Telegram handlers keep the default and are
# unaffected (each process has its own context).
_bot_channel: ContextVar[ChannelType] = ContextVar("bot_channel", default=ChannelType.telegram)


def set_current_channel(channel: ChannelType) -> None:
    _bot_channel.set(channel)


def current_channel() -> ChannelType:
    return _bot_channel.get()


LIST_ALL_TARGET_KEYWORDS = ("محصول", "کالا")
LIST_ALL_QUANTIFIER_KEYWORDS = ("همه", "تمام", "کل", "لیست", "چیا")
LIST_ALL_QUESTION_KEYWORDS = ("چه", "چی")
LIST_ALL_HAVE_KEYWORDS = ("دارید", "دارین", "داری", "دارد")
CATEGORY_KEYWORDS = ("دسته بندی", "دسته‌بندی", "دسته‌ها", "دسته ها")
SPECIFIC_PRODUCT_MARKERS = (
    "این محصول",
    "این کالا",
    "همین محصول",
    "همون محصول",
    "آن محصول",
    "اون محصول",
    "این یکی",
)
FAQ_LIST_KEYWORDS = ("سوالات متداول", "سوال متداول", "سوالات پرتکرار", "faq")
PHOTO_REQUEST_KEYWORDS = ("عکس", "تصویر", "فوتو")
PLURAL_REFERENCE_KEYWORDS = (
    "دوتا",
    "دو تا",
    "سه‌تا",
    "سه تا",
    "چندتا",
    "چند تا",
    "هردو",
    "هر دو",
    "همشون",
    "همه‌شون",
    "همه شون",
)

# In-memory cooldown on top of the shared per-shop admission layer (app/core/quota.py): it stops
# accidental double-sends before any DB/LLM work. Stale entries are pruned in text_handler.
_last_message_at: dict[int, float] = {}
_COOLDOWN_PRUNE_THRESHOLD = 5000
_COOLDOWN_STALE_SECONDS = 300.0


def resolve_start_payload(session, payload: str | None) -> tuple[Shop | None, Product | None]:
    if not payload:
        return None, None

    shop_key, product_slug = (payload.split("__", 1) if "__" in payload else (payload, None))

    # Structured deep links (t.me/bot?start=<code>) carry the shop's short ASCII telegram_code,
    # because Telegram rejects Persian/space characters in the start parameter; old links and
    # manually typed "/start <slug>" payloads still resolve by shop slug.
    shop = session.scalar(select(Shop).where(Shop.telegram_code == shop_key))
    if shop is None:
        shop = session.scalar(select(Shop).where(Shop.slug == shop_key))
    if shop is None:
        return None, None

    if product_slug is not None:
        product = session.scalar(
            select(Product).where(Product.shop_id == shop.id, Product.slug == product_slug)
        )
        return shop, product
    return shop, None


def _is_list_all_intent(text: str) -> bool:
    if any(marker in text for marker in SPECIFIC_PRODUCT_MARKERS):
        return False  # e.g. "این محصول چی داره؟" is about one item, not the whole catalog

    if any(k in text for k in CATEGORY_KEYWORDS):
        return True  # explicit ask for categories always shows the real, admin-defined list

    has_target = any(k in text for k in LIST_ALL_TARGET_KEYWORDS)
    if not has_target:
        return False

    has_quantifier = any(k in text for k in LIST_ALL_QUANTIFIER_KEYWORDS)
    has_question_have = any(q in text for q in LIST_ALL_QUESTION_KEYWORDS) and any(
        h in text for h in LIST_ALL_HAVE_KEYWORDS
    )
    return has_quantifier or has_question_have


def _is_faq_list_intent(text: str) -> bool:
    return any(k in text.lower() for k in FAQ_LIST_KEYWORDS)


def _is_photo_request_intent(text: str) -> bool:
    return any(k in text for k in PHOTO_REQUEST_KEYWORDS)


def _resolve_active_products(
    session, conversation: Conversation, shop: Shop, user_text: str
) -> list[Product]:
    """Finds the product(s) the customer is most likely asking about: the pinned product in
    sales mode; otherwise, in consultation mode, every product named directly in this message
    (e.g. "عکس این دو تا هدفونو بفرست" naming two models by title) takes priority. A plural
    reference with nothing named ("هردو", "این دوتا") falls back to whichever products were
    recently shown, since that is what "these two" refers to; a singular reference (or no cue at
    all) falls back to just the single last-discussed product, as before. Only runs a semantic
    search on the request text itself when nothing else matched."""
    if conversation.mode == ConversationMode.sales:
        product = session.get(Product, conversation.product_id)
        return [product] if product else []

    all_products = session.scalars(select(Product).where(Product.shop_id == shop.id)).all()
    named_products = find_named_products(all_products, user_text)
    if named_products:
        return named_products

    recent_ids = conversation.state.get("recent_product_ids") or []
    recent_products = list_products_by_ids(session, shop.id, recent_ids)
    if recent_products and any(k in user_text for k in PLURAL_REFERENCE_KEYWORDS):
        return recent_products

    last_product_id = conversation.state.get("last_product_id")
    if last_product_id:
        product = session.get(Product, last_product_id)
        return [product] if product else []

    products = CatalogService.search(session, shop.id, user_text)
    return [products[0]] if products else []


def _category_keyboard(categories: list[str]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(category, callback_data=f"cat|{category}")] for category in categories]
    return InlineKeyboardMarkup(rows)


def _faq_keyboard(faqs: list[Faq]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(faq.question, callback_data=f"faq|{faq.id}")] for faq in faqs]
    return InlineKeyboardMarkup(rows)


async def _show_faq_list(bot: Bot, chat_id: int, session, shop_id: int) -> str:
    """Shows the FAQ question picker. Returns text to log into conversation history."""
    faqs = session.scalars(select(Faq).where(Faq.shop_id == shop_id)).all()
    if not faqs:
        text = "هنوز سوال متداولی ثبت نشده است."
        await bot.send_message(chat_id=chat_id, text=text)
        return text

    text = "لطفاً یکی از سوالات متداول را انتخاب کنید:"
    await bot.send_message(chat_id=chat_id, text=text, reply_markup=_faq_keyboard(faqs))
    return text


async def _show_categories(bot: Bot, chat_id: int, session, shop_id: int, conversation_id: int) -> str:
    """Shows the category picker, or skips straight to the product page if there's only one
    category. Returns text to log into conversation history."""
    categories = list_categories(session, shop_id)
    if not categories:
        text = "هنوز محصولی ثبت نشده است."
        await bot.send_message(chat_id=chat_id, text=text)
        return text

    if len(categories) == 1:
        return await _send_product_page(bot, chat_id, session, shop_id, categories[0], 0, conversation_id)

    text = "لطفاً یک دسته‌بندی را انتخاب کنید:"
    await bot.send_message(chat_id=chat_id, text=text, reply_markup=_category_keyboard(categories))
    return text


async def _send_product_page(
    bot: Bot, chat_id: int, session, shop_id: int, category: str, offset: int, conversation_id: int
) -> str:
    """Sends one photo/text card per product in the page, then a trailing nav message. Returns the
    combined product text for logging into conversation history."""
    products, has_more = list_products_page(session, shop_id, category, offset)
    if not products:
        text = "محصولی در این دسته‌بندی یافت نشد."
        await bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 دسته‌بندی‌ها", callback_data="cats")]]),
        )
        return text

    product_texts = []
    for product in products:
        caption = format_product(product)
        product_texts.append(caption)
        if product.image_url:
            await bot.send_photo(chat_id=chat_id, photo=product.image_url, caption=caption)
        else:
            await bot.send_message(chat_id=chat_id, text=caption)
        session.add(
            Event(
                shop_id=shop_id,
                conversation_id=conversation_id,
                type=EventType.product_view,
                metadata_={"product_id": product.id},
            )
        )

    nav_row = []
    if has_more:
        nav_row.append(
            InlineKeyboardButton("➡️ ادامه", callback_data=f"more|{category}|{offset + PAGE_SIZE}")
        )
    nav_row.append(InlineKeyboardButton("🔙 دسته‌بندی‌ها", callback_data="cats"))
    await bot.send_message(
        chat_id=chat_id,
        text="صفحه بعد یا بازگشت به دسته‌بندی‌ها:",
        reply_markup=InlineKeyboardMarkup([nav_row]),
    )

    return "\n\n".join(product_texts)


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Shop slugs can now be Persian names (e.g. "جهان") typed straight after /start, which
    # Telegram splits into multiple words by whitespace — join them back into one payload.
    payload = " ".join(context.args) if context.args else None
    session = SessionLocal()
    try:
        shop, product = resolve_start_payload(session, payload)
        if shop is None and payload is None:
            if ChatService.find_active(session, current_channel(), str(update.effective_user.id)):
                # User has an ongoing conversation but re-sent /start with no slug — keep
                # going there instead of erroring, no need to re-share the shop's deep link.
                await update.message.reply_text(
                    "گفتگوی قبلی شما هنوز ادامه دارد؛ می‌توانید همینجا پیام بدهید."
                )
                return

        if shop is None:
            await update.message.reply_text(
                "فروشگاه یا محصول مورد نظر پیدا نشد. لطفاً از لینک صحیح فروشگاه استفاده کنید."
            )
            return

        identity = ChatService.get_or_create_identity(
            session,
            shop,
            current_channel(),
            str(update.effective_user.id),
            display_name=update.effective_user.full_name,
        )
        try:
            turn = ChatService.start(session, identity, shop, product)
        except QuotaExceeded as exc:
            await update.message.reply_text(exc.detail)
            return
        except Exception:
            logger.exception("telegram start failed for shop %s", shop.id)
            await update.message.reply_text(
                "سرویس پاسخ‌گویی موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید."
            )
            return
        if product and product.image_url:
            await update.message.reply_photo(photo=product.image_url, caption=turn.text)
        else:
            await update.message.reply_text(turn.text)

        if product is None and shop.smart_engagement_enabled and shop.starter_messages:
            # Consultation entry (no specific product): just the welcome message and optional
            # starter-message suggestions. Categories are only sent if the user asks for them
            # (see _is_list_all_intent), and only when the admin has actually defined some.
            keyboard = ReplyKeyboardMarkup(
                [[KeyboardButton(text)] for text in shop.starter_messages],
                resize_keyboard=True,
                one_time_keyboard=True,
            )
            await update.message.reply_text(
                "می‌توانید یکی از پیشنهادها را انتخاب کنید یا سوال خودتان را بنویسید:",
                reply_markup=keyboard,
            )
    finally:
        session.close()


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = SessionLocal()
    try:
        active = ChatService.find_active(session, current_channel(), str(update.effective_user.id))
        if active is None:
            await update.message.reply_text(
                "لطفاً ابتدا از لینک فروشگاه یا محصول وارد شوید (/start <لینک>)."
            )
            return
        _, conversation = active

        text = update.message.text or ""
        user_id = update.effective_user.id
        if len(text) > settings.max_message_chars:
            await update.message.reply_text(
                f"پیام شما خیلی طولانی است (حداکثر {settings.max_message_chars} کاراکتر)."
            )
            return

        now = time.monotonic()
        if now - _last_message_at.get(user_id, 0.0) < settings.message_cooldown_seconds:
            await update.message.reply_text("لطفاً کمی آرام‌تر پیام بفرستید.")
            return
        if len(_last_message_at) > _COOLDOWN_PRUNE_THRESHOLD:
            cutoff = now - _COOLDOWN_STALE_SECONDS
            for stale in [k for k, ts in _last_message_at.items() if ts < cutoff]:
                _last_message_at.pop(stale, None)
        _last_message_at[user_id] = now

        shop = session.get(Shop, conversation.shop_id)

        if _is_faq_list_intent(text):
            logged_text = await _show_faq_list(context.bot, update.effective_chat.id, session, shop.id)
            session.add(
                Message(conversation_id=conversation.id, role=MessageRole.assistant, content=logged_text)
            )
            session.commit()
            return

        if _is_list_all_intent(text):
            logged_text = await _show_categories(
                context.bot, update.effective_chat.id, session, shop.id, conversation.id
            )
            session.add(
                Message(conversation_id=conversation.id, role=MessageRole.assistant, content=logged_text)
            )
            session.commit()
            return

        if _is_photo_request_intent(text):
            products = _resolve_active_products(session, conversation, shop, text)
            if not products:
                logged_text = "هنوز محصول خاصی انتخاب نشده تا عکسش رو برات بفرستم."
                await update.message.reply_text(logged_text)
            else:
                sent_titles = []
                missing_titles = []
                for product in products:
                    if product.image_url:
                        await context.bot.send_photo(
                            chat_id=update.effective_chat.id,
                            photo=product.image_url,
                            caption=product.title,
                        )
                        sent_titles.append(product.title)
                    else:
                        missing_titles.append(product.title)
                if missing_titles:
                    await update.message.reply_text(
                        f"متاسفانه برای «{'، '.join(missing_titles)}» عکسی ثبت نشده."
                    )
                logged_parts = []
                if sent_titles:
                    logged_parts.append(f"[عکس محصولات {'، '.join(sent_titles)} ارسال شد]")
                if missing_titles:
                    logged_parts.append(f"متاسفانه برای «{'، '.join(missing_titles)}» عکسی ثبت نشده.")
                logged_text = "\n".join(logged_parts)
            session.add(
                Message(conversation_id=conversation.id, role=MessageRole.assistant, content=logged_text)
            )
            session.commit()
            return

        try:
            turn = ChatService.send(session, conversation, shop, text)
        except QuotaExceeded as exc:
            await update.message.reply_text(exc.detail)
            return
        except Exception:
            logger.exception("telegram turn failed for shop %s", shop.id)
            await update.message.reply_text(
                "سرویس پاسخ‌گویی موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید."
            )
            return
        await update.message.reply_text(turn.text)
    finally:
        session.close()


NEED_START_TEXT = "لطفاً ابتدا از لینک فروشگاه یا محصول وارد شوید (/start <لینک>)."
SERVICE_DOWN_TEXT = "سرویس پاسخ‌گویی موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید."


async def newchat_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = SessionLocal()
    try:
        active = ChatService.find_active(
            session, current_channel(), str(update.effective_user.id)
        )
        if active is None:
            await update.message.reply_text(NEED_START_TEXT)
            return
        identity, conversation = active
        shop = session.get(Shop, conversation.shop_id)
        try:
            turn = ChatService.start(session, identity, shop, None)
        except QuotaExceeded as exc:
            await update.message.reply_text(exc.detail)
            return
        except Exception:
            logger.exception("telegram newchat failed for shop %s", shop.id)
            await update.message.reply_text(SERVICE_DOWN_TEXT)
            return
        await update.message.reply_text("گفتگوی جدید شروع شد.\n\n" + turn.text)
    finally:
        session.close()


async def history_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = SessionLocal()
    try:
        active = ChatService.find_active(
            session, current_channel(), str(update.effective_user.id)
        )
        if active is None:
            await update.message.reply_text(NEED_START_TEXT)
            return
        identity, _ = active
        conversations = session.scalars(
            select(Conversation)
            .where(Conversation.channel_identity_id == identity.id)
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            .limit(8)
        ).all()
        if not conversations:
            await update.message.reply_text("هنوز گفتگویی ثبت نشده است.")
            return
        rows = []
        for conversation in conversations:
            mode_label = "فروش" if conversation.mode == ConversationMode.sales else "مشاوره"
            when = conversation.created_at.strftime("%m/%d %H:%M") if conversation.created_at else ""
            marker = " (فعال)" if identity.active_conversation_id == conversation.id else ""
            rows.append(
                [
                    InlineKeyboardButton(
                        f"{when} · {mode_label}{marker}",
                        callback_data=f"nav:resume:{conversation.id}",
                    )
                ]
            )
        await update.message.reply_text(
            "یکی از گفتگوهای قبلی را برای ادامه انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(rows),
        )
    finally:
        session.close()


async def usage_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = SessionLocal()
    try:
        active = ChatService.find_active(
            session, current_channel(), str(update.effective_user.id)
        )
        if active is None:
            await update.message.reply_text(NEED_START_TEXT)
            return
        _, conversation = active
        shop = session.get(Shop, conversation.shop_id)
        plan = effective_plan(session, shop)
        daily = Admission.daily_turns(session, shop.id)
        month = Admission.month_usage(session, shop.id)
        remaining = max(plan.monthly_turns - month.turns, 0)
        await update.message.reply_text(
            "\n".join(
                [
                    "📊 مصرف و سهمیه",
                    f"پلن: {plan.label}",
                    f"امروز: {daily:,} از {plan.daily_turns:,} گفتگو",
                    f"این ماه: {month.turns:,} از {plan.monthly_turns:,} گفتگو",
                    f"باقیماندهٔ این ماه: {remaining:,} گفتگو",
                    f"هزینهٔ مدل این ماه: {month.cost_toman:,.0f} تومان",
                ]
            )
        )
    finally:
        session.close()


async def nav_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    data = query.data or ""
    await query.answer()
    if not data.startswith("nav:resume:"):
        return
    session = SessionLocal()
    try:
        try:
            conversation_id = int(data.rsplit(":", 1)[-1])
        except ValueError:
            return
        active = ChatService.find_active(
            session, current_channel(), str(update.effective_user.id)
        )
        if active is None:
            return
        identity, _ = active
        conversation = session.get(Conversation, conversation_id)
        if conversation is None or conversation.channel_identity_id != identity.id:
            await query.message.reply_text("این گفتگو پیدا نشد.")
            return
        identity.active_conversation_id = conversation.id
        session.add(identity)
        session.commit()
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("این گفتگو فعال شد؛ پیام بعدی شما در همین گفتگو ثبت می‌شود.")
    finally:
        session.close()


async def catalog_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    await query.edit_message_reply_markup(reply_markup=None)
    session = SessionLocal()
    try:
        active = ChatService.find_active(session, current_channel(), str(update.effective_user.id))
        if active is None:
            return
        _, conversation = active
        shop = session.get(Shop, conversation.shop_id)
        chat_id = update.effective_chat.id

        data = query.data
        if data == "cats":
            logged_text = await _show_categories(context.bot, chat_id, session, shop.id, conversation.id)
        elif data.startswith("cat|"):
            category = data.split("|", 1)[1]
            logged_text = await _send_product_page(
                context.bot, chat_id, session, shop.id, category, 0, conversation.id
            )
        elif data.startswith("more|"):
            _, category, offset_str = data.split("|", 2)
            logged_text = await _send_product_page(
                context.bot, chat_id, session, shop.id, category, int(offset_str), conversation.id
            )
        elif data.startswith("faq|"):
            faq_id = int(data.split("|", 1)[1])
            faq = session.get(Faq, faq_id)
            if faq is None or faq.shop_id != shop.id:
                return
            await context.bot.send_message(chat_id=chat_id, text=faq.answer)
            session.add(
                Event(
                    shop_id=shop.id,
                    conversation_id=conversation.id,
                    type=EventType.faq_asked,
                    metadata_={"faq_id": faq.id},
                )
            )
            logged_text = faq.answer
        else:
            return

        session.add(
            Message(conversation_id=conversation.id, role=MessageRole.assistant, content=logged_text)
        )
        session.commit()
    finally:
        session.close()
