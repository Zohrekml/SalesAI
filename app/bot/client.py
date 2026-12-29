from telegram import BotCommand
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from app.bot.handlers import (
    catalog_callback_handler,
    history_handler,
    nav_callback_handler,
    newchat_handler,
    start_handler,
    text_handler,
    usage_handler,
)
from app.config import settings


async def _post_init(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            BotCommand("start", "شروع / ورود با لینک فروشگاه"),
            BotCommand("newchat", "شروع گفتگوی جدید"),
            BotCommand("history", "گفتگوهای قبلی"),
            BotCommand("usage", "مصرف و سهمیه"),
        ]
    )


def build_application() -> Application:
    builder = Application.builder().token(settings.telegram_bot_token).post_init(_post_init)
    if settings.telegram_proxy:
        builder = builder.proxy(settings.telegram_proxy)
    application = builder.build()
    application.add_handler(CommandHandler("start", start_handler))
    application.add_handler(CommandHandler("newchat", newchat_handler))
    application.add_handler(CommandHandler("history", history_handler))
    application.add_handler(CommandHandler("usage", usage_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    application.add_handler(CallbackQueryHandler(nav_callback_handler, pattern=r"^nav:"))
    application.add_handler(
        CallbackQueryHandler(catalog_callback_handler, pattern=r"^(cats$|cat\||more\||faq\|)")
    )
    return application


def run_bot() -> None:
    application = build_application()
    application.run_polling()
