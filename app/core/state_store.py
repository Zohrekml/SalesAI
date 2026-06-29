import json

from app.core.redis_client import get_redis_client

STATE_TTL_SECONDS = 60 * 60 * 24  # active conversations only; Postgres holds the durable copy


class RedisStateStore:
    """Fast per-conversation state cache, keyed `state:{shop_id}:{user_id}` as required by the
    multi-tenant isolation rules. This is a cache, not the source of truth: `Conversation.state`
    in Postgres is durable and is what the orchestrator rehydrates from on a cache miss (e.g.
    after a Redis restart)."""

    @staticmethod
    def _key(shop_id: int, user_id: int) -> str:
        return f"state:{shop_id}:{user_id}"

    @staticmethod
    def get(shop_id: int, user_id: int) -> dict | None:
        raw = get_redis_client().get(RedisStateStore._key(shop_id, user_id))
        return json.loads(raw) if raw else None

    @staticmethod
    def set(shop_id: int, user_id: int, state: dict) -> None:
        get_redis_client().set(
            RedisStateStore._key(shop_id, user_id),
            json.dumps(state, ensure_ascii=False),
            ex=STATE_TTL_SECONDS,
        )

    @staticmethod
    def clear(shop_id: int, user_id: int) -> None:
        get_redis_client().delete(RedisStateStore._key(shop_id, user_id))
