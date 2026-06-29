import json

from app.core.redis_client import get_redis_client

SHOP_CONFIG_TTL_SECONDS = 60 * 30


class ShopConfigCache:
    """Caches the admin-editable fields used to build the agent's prompts (tone, rules,
    description, ...) so the orchestrator doesn't need a fresh read for every turn. Must be
    invalidated explicitly whenever `PATCH /api/shop` changes any of these fields — see
    `app/api/shop.py::update_shop` — so an admin edit is reflected on the very next message."""

    @staticmethod
    def _key(shop_id: int) -> str:
        return f"shop_config:{shop_id}"

    @staticmethod
    def get(shop_id: int) -> dict | None:
        raw = get_redis_client().get(ShopConfigCache._key(shop_id))
        return json.loads(raw) if raw else None

    @staticmethod
    def set(shop_id: int, config: dict) -> None:
        get_redis_client().set(
            ShopConfigCache._key(shop_id), json.dumps(config, ensure_ascii=False), ex=SHOP_CONFIG_TTL_SECONDS
        )

    @staticmethod
    def invalidate(shop_id: int) -> None:
        get_redis_client().delete(ShopConfigCache._key(shop_id))
