"""Bale (Iranian messenger) bot adapter.

Bale's Bot API is based on Telegram's Bot API (https://tapi.bale.ai/bot<token>/METHOD), so this
module talks to it over plain HTTP with httpx and feeds incoming updates into the existing shared
handlers through small python-telegram-bot compatible shim objects. The conversation logic stays
in one place (`app/bot/handlers.py`) and only the channel type (`ChannelType.bale`) differs.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.bot.handlers import (
    catalog_callback_handler,
    history_handler,
    nav_callback_handler,
    newchat_handler,
    set_current_channel,
    start_handler,
    text_handler,
    usage_handler,
)
from app.config import settings
from app.db.models import ChannelType

logger = logging.getLogger(__name__)

BALE_COMMANDS: list[dict[str, str]] = [
    {"command": "start", "description": "شروع / ورود با لینک فروشگاه"},
    {"command": "newchat", "description": "شروع گفتگوی جدید"},
    {"command": "history", "description": "گفتگوهای قبلی"},
    {"command": "usage", "description": "مصرف و سهمیه"},
]


class BaleAPIError(RuntimeError):
    def __init__(self, method: str, description: str, error_code: int | None = None) -> None:
        self.method = method
        self.description = description
        self.error_code = error_code
        super().__init__(f"Bale API {method} failed: {description} ({error_code})")


def markup_to_dict(markup: Any) -> Any:
    """Converts python-telegram-bot keyboard objects to plain dicts (Bale speaks the same JSON)."""
    if markup is None or isinstance(markup, dict):
        return markup
    to_dict = getattr(markup, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    return markup


class BaleAPI:
    """Thin async client for the Bale Bot API (all requests are POSTed as JSON)."""

    def __init__(
        self,
        token: str,
        base_url: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 30.0,
    ) -> None:
        token = (token or "").strip()
        if not token:
            raise ValueError("Bale bot token is required")
        base = (base_url or settings.bale_api_base).rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=f"{base}{token}/", timeout=timeout, transport=transport
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def call(
        self,
        method: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        data = {key: value for key, value in (payload or {}).items() if value is not None}
        kwargs: dict[str, Any] = {"json": data}
        if timeout is not None:
            kwargs["timeout"] = timeout
        try:
            response = await self._client.post(method, **kwargs)
        except httpx.HTTPError as exc:
            raise BaleAPIError(method, f"network error: {exc}") from exc
        try:
            body = response.json()
        except ValueError as exc:
            raise BaleAPIError(
                method, f"invalid JSON response (HTTP {response.status_code})", response.status_code
            ) from exc
        if not isinstance(body, dict) or not body.get("ok"):
            description = (
                body.get("description") if isinstance(body, dict) else None
            ) or f"HTTP {response.status_code}"
            error_code = (
                body.get("error_code") if isinstance(body, dict) else response.status_code
            )
            raise BaleAPIError(method, str(description), error_code)
        return body.get("result")

    async def get_me(self) -> dict[str, Any]:
        return await self.call("getMe") or {}

    async def set_my_commands(self, commands: list[dict[str, str]] | None = None) -> Any:
        return await self.call("setMyCommands", {"commands": commands or BALE_COMMANDS})

    async def get_updates(
        self, offset: int | None = None, timeout: int = 25, limit: int = 50
    ) -> list[dict[str, Any]]:
        result = await self.call(
            "getUpdates",
            {"offset": offset, "timeout": timeout, "limit": limit},
            timeout=timeout + 10,
        )
        return list(result or [])

    async def send_message(self, chat_id: int, text: str, reply_markup: Any = None) -> Any:
        return await self.call(
            "sendMessage",
            {"chat_id": chat_id, "text": text, "reply_markup": markup_to_dict(reply_markup)},
        )

    async def send_photo(
        self,
        chat_id: int,
        photo: str,
        caption: str | None = None,
        reply_markup: Any = None,
    ) -> Any:
        return await self.call(
            "sendPhoto",
            {
                "chat_id": chat_id,
                "photo": photo,
                "caption": caption,
                "reply_markup": markup_to_dict(reply_markup),
            },
        )

    async def edit_message_reply_markup(
        self, chat_id: int, message_id: int, reply_markup: Any = None
    ) -> Any:
        markup = markup_to_dict(reply_markup)
        if markup is None:
            # An empty inline keyboard removes the buttons (Telegram-compatible semantics).
            markup = {"inline_keyboard": []}
        return await self.call(
            "editMessageReplyMarkup",
            {"chat_id": chat_id, "message_id": message_id, "reply_markup": markup},
        )

    async def answer_callback_query(self, callback_query_id: str, text: str | None = None) -> Any:
        return await self.call(
            "answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text}
        )


# ── python-telegram-bot compatible shims ─────────────────────────────────────────────────────


class BaleUser:
    def __init__(self, data: dict[str, Any]) -> None:
        self.id = int(data.get("id") or 0)
        self.first_name = data.get("first_name") or ""
        self.last_name = data.get("last_name") or ""
        self.username = data.get("username") or None

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip() or str(self.id)


class BaleChat:
    def __init__(self, data: dict[str, Any]) -> None:
        self.id = int(data.get("id") or 0)
        self.type = data.get("type") or "private"


class BaleBotProxy:
    """Implements the small `context.bot` surface used by the shared handlers."""

    def __init__(self, api: Any) -> None:
        self._api = api

    async def send_message(self, chat_id: int, text: str, reply_markup: Any = None, **_: Any) -> Any:
        return await self._api.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)

    async def send_photo(
        self,
        chat_id: int,
        photo: str,
        caption: str | None = None,
        reply_markup: Any = None,
        **_: Any,
    ) -> Any:
        return await self._api.send_photo(
            chat_id=chat_id, photo=photo, caption=caption, reply_markup=reply_markup
        )

    async def edit_message_reply_markup(
        self, chat_id: int, message_id: int, reply_markup: Any = None
    ) -> Any:
        return await self._api.edit_message_reply_markup(
            chat_id=chat_id, message_id=message_id, reply_markup=reply_markup
        )

    async def answer_callback_query(self, callback_query_id: str, text: str | None = None) -> Any:
        return await self._api.answer_callback_query(callback_query_id=callback_query_id, text=text)


class BaleMessage:
    def __init__(self, data: dict[str, Any], bot: BaleBotProxy) -> None:
        self._bot = bot
        self.message_id = int(data.get("message_id") or 0)
        self.text = data.get("text")
        self.chat = BaleChat(data.get("chat") or data.get("from") or {})
        sender = data.get("from") or data.get("sender") or data.get("chat") or {}
        self.from_user = BaleUser(sender) if sender.get("id") is not None else None

    async def reply_text(self, text: str, reply_markup: Any = None, **_: Any) -> Any:
        return await self._bot.send_message(
            chat_id=self.chat.id, text=text, reply_markup=reply_markup
        )

    async def reply_photo(
        self, photo: str, caption: str | None = None, reply_markup: Any = None, **_: Any
    ) -> Any:
        return await self._bot.send_photo(
            chat_id=self.chat.id, photo=photo, caption=caption, reply_markup=reply_markup
        )


class BaleCallbackQuery:
    def __init__(self, data: dict[str, Any], bot: BaleBotProxy) -> None:
        self._bot = bot
        self.id = str(data.get("id") or "")
        self.data = data.get("data") or ""
        sender = data.get("from") or data.get("sender") or {}
        self.from_user = BaleUser(sender) if sender.get("id") is not None else None
        message_data = data.get("message")
        self.message = (
            BaleMessage(message_data, bot) if isinstance(message_data, dict) else None
        )

    async def answer(self, text: str | None = None, **_: Any) -> Any:
        return await self._bot.answer_callback_query(callback_query_id=self.id, text=text)

    async def edit_message_reply_markup(self, reply_markup: Any = None, **_: Any) -> Any:
        if self.message is None:
            return None
        return await self._bot.edit_message_reply_markup(
            chat_id=self.message.chat.id,
            message_id=self.message.message_id,
            reply_markup=reply_markup,
        )


class BaleUpdate:
    def __init__(self, data: dict[str, Any], bot: BaleBotProxy) -> None:
        self.update_id = int(data.get("update_id") or 0)
        self.message = (
            BaleMessage(data["message"], bot) if isinstance(data.get("message"), dict) else None
        )
        self.callback_query = (
            BaleCallbackQuery(data["callback_query"], bot)
            if isinstance(data.get("callback_query"), dict)
            else None
        )
        user = None
        if self.message is not None and self.message.from_user is not None:
            user = self.message.from_user
        elif self.callback_query is not None and self.callback_query.from_user is not None:
            user = self.callback_query.from_user
        self.effective_user = user
        chat = None
        if self.message is not None:
            chat = self.message.chat
        elif self.callback_query is not None and self.callback_query.message is not None:
            chat = self.callback_query.message.chat
        self.effective_chat = chat


class BaleContext:
    def __init__(self, bot: BaleBotProxy, args: list[str] | None = None) -> None:
        self.bot = bot
        self.args = list(args or [])


# ── polling runner ───────────────────────────────────────────────────────────────────────────


def _command_handler(name: str):
    # Resolved on every call (not a module-level dict) so the handlers stay patchable in tests and
    # always refer to the current module attributes.
    return {
        "start": start_handler,
        "newchat": newchat_handler,
        "history": history_handler,
        "usage": usage_handler,
    }.get(name)


def _is_catalog_callback(data: str) -> bool:
    return data == "cats" or data.startswith(("cat|", "more|", "faq|"))


class BaleBotRunner:
    """Long-polls Bale getUpdates and dispatches each update to the shared handlers."""

    def __init__(self, api: Any, poll_timeout: int = 25) -> None:
        self.api = api
        self.bot = BaleBotProxy(api)
        self.poll_timeout = poll_timeout

    async def handle_update(self, raw_update: dict[str, Any]) -> None:
        set_current_channel(ChannelType.bale)
        update = BaleUpdate(raw_update, self.bot)
        context = BaleContext(self.bot)
        try:
            if update.callback_query is not None:
                await self._handle_callback(update, context)
            elif update.message is not None and update.effective_user is not None:
                await self._handle_message(update, context)
        except Exception:
            logger.exception("bale update %s failed", raw_update.get("update_id"))

    async def _handle_callback(self, update: BaleUpdate, context: BaleContext) -> None:
        query = update.callback_query
        data = query.data or ""
        if data.startswith("nav:"):
            await nav_callback_handler(update, context)
        elif _is_catalog_callback(data):
            await catalog_callback_handler(update, context)
        else:
            await query.answer()

    async def _handle_message(self, update: BaleUpdate, context: BaleContext) -> None:
        text = (update.message.text or "").strip()
        if not text:
            return
        if text.startswith("/"):
            parts = text.split()
            command = parts[0][1:].split("@", 1)[0].lower()
            handler = _command_handler(command)
            if handler is None:
                return
            context.args = parts[1:]
            await handler(update, context)
            return
        await text_handler(update, context)

    async def run(self) -> None:
        try:
            await self.api.set_my_commands(BALE_COMMANDS)
        except Exception:
            logger.warning("could not register Bale bot commands", exc_info=True)
        try:
            me = await self.api.get_me()
            logger.info("Bale bot started as @%s", (me or {}).get("username", "?"))
        except Exception:
            logger.warning("could not call Bale getMe", exc_info=True)

        offset: int | None = None
        while True:
            try:
                updates = await self.api.get_updates(offset=offset, timeout=self.poll_timeout)
            except BaleAPIError:
                logger.warning("Bale getUpdates failed; retrying in 3s", exc_info=True)
                await asyncio.sleep(3)
                continue
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("unexpected Bale polling error; retrying in 3s")
                await asyncio.sleep(3)
                continue
            for raw in updates or []:
                try:
                    update_id = int(raw.get("update_id"))
                except (TypeError, ValueError):
                    continue
                if offset is None or update_id >= offset:
                    offset = update_id + 1
                await self.handle_update(raw)


async def run_bale_bot(
    token: str | None = None,
    *,
    api: Any | None = None,
    poll_timeout: int = 25,
) -> None:
    bot_token = (token if token is not None else settings.bale_bot_token).strip()
    if not bot_token and api is None:
        raise RuntimeError(
            "BALE_BOT_TOKEN تنظیم نشده است؛ در بله با @botfather یک بازو بساز و توکن را در .env بگذار."
        )
    client = api or BaleAPI(bot_token)
    runner = BaleBotRunner(client, poll_timeout=poll_timeout)
    try:
        await runner.run()
    finally:
        if api is None:
            await client.aclose()
