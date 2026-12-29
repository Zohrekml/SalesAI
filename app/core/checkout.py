import base64
import hashlib
import hmac

_KEY_CONTEXT = b"sales-assistant:checkout-token:v1"


def _key(secret: str) -> bytes:
    return hmac.new(secret.encode("utf-8"), _KEY_CONTEXT, hashlib.sha256).digest()


def _digest(product_id: int, conversation_id: int, secret: str) -> str:
    message = f"{product_id}:{conversation_id}".encode("utf-8")
    digest = hmac.new(_key(secret), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def sign_checkout(product_id: int, conversation_id: int, secret: str) -> str:
    """Token embedded in widget product-card checkout links. It only authorizes recording a
    purchase_click for that exact (product, conversation) pair, so third parties cannot
    fabricate clicks for arbitrary product/conversation ids."""
    return _digest(product_id, conversation_id, secret)


def verify_checkout(product_id: int, conversation_id: int, token: str | None, secret: str) -> bool:
    if not token:
        return False
    expected = _digest(product_id, conversation_id, secret)
    return hmac.compare_digest(token.encode("utf-8", "replace"), expected.encode("ascii"))
