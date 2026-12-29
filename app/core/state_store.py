import json
import logging

from app.core.redis_client import get_redis_client

logger = logging.getLogger(__name__)

STATE_TTL_SECONDS = 60 * 60 * 24  # active conversations only; Postgres holds the durable copy


class RedisStateStore:
    """Fast per-conversation state cache, keyed `state:{shop_id}:{conversation_id}`. Keying by
    conversation (not by person) keeps two parallel chats of the same visitor isolated. This is a
    cache, not the source of truth: `Conversation.state` in Postgres is durable and is what the
    orchestrator rehydrates from on a cache miss (e.g. after a Redis restart). Redis failures are
    logged and swallowed so a cache outage cannot break a turn."""

    @staticmethod
    def _key(shop_id: int, conversation_id: int) -> str:
        return f"state:{shop_id}:{conversation_id}"

    @staticmethod
    def get(shop_id: int, conversation_id: int) -> dict | None:
        try:
            raw = get_redis_client().get(RedisStateStore._key(shop_id, conversation_id))
            return json.loads(raw) if raw else None
        except Exception:
            logger.warning(
                "state cache read failed for shop %s conversation %s; using Postgres",
                shop_id,
                conversation_id,
                exc_info=True,
            )
            return None

    @staticmethod
    def set(shop_id: int, conversation_id: int, state: dict) -> None:
        try:
            get_redis_client().set(
                RedisStateStore._key(shop_id, conversation_id),
                json.dumps(state, ensure_ascii=False),
                ex=STATE_TTL_SECONDS,
            )
        except Exception:
            logger.warning(
                "state cache write failed for shop %s conversation %s; continuing",
                shop_id,
                conversation_id,
                exc_info=True,
            )

    @staticmethod
    def clear(shop_id: int, conversation_id: int) -> None:
        try:
            get_redis_client().delete(RedisStateStore._key(shop_id, conversation_id))
        except Exception:
            logger.warning(
                "state cache delete failed for shop %s conversation %s; continuing",
                shop_id,
                conversation_id,
                exc_info=True,
            )
