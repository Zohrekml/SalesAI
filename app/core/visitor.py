import base64
import hashlib
import hmac
import re
import secrets

COOKIE_MAX_AGE = 60 * 60 * 24 * 180
_VISITOR_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_KEY_CONTEXT = b"sales-assistant:visitor-cookie:v1"
MAX_TOKEN_LENGTH = 160


def new_visitor_id() -> str:
    return secrets.token_urlsafe(16)


def _key(secret: str) -> bytes:
    # Domain-separated key: the admin JWT secret is never used directly as the cookie key, so an
    # admin token cannot be replayed as a visitor cookie and vice versa.
    return hmac.new(secret.encode("utf-8"), _KEY_CONTEXT, hashlib.sha256).digest()


def _signature(shop_id: int, visitor_id: str, secret: str) -> str:
    message = f"{shop_id}:{visitor_id}".encode("utf-8")
    digest = hmac.new(_key(secret), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def sign_visitor_id(visitor_id: str, secret: str, shop_id: int) -> str:
    return f"{visitor_id}.{_signature(shop_id, visitor_id, secret)}"


def verify_visitor_id(token: str | None, secret: str, shop_id: int) -> str | None:
    """Returns the visitor id only when the HMAC matches for this shop; a tampered cookie,
    a cookie copied from another shop, or a non-visitor token is treated as a new visitor."""
    if not token or len(token) > MAX_TOKEN_LENGTH or "." not in token:
        return None
    visitor_id, signature = token.rsplit(".", 1)
    if not _VISITOR_ID_RE.match(visitor_id):
        return None
    expected = _signature(shop_id, visitor_id, secret)
    # Compare as bytes: compare_digest rejects non-ASCII str values with TypeError.
    if not hmac.compare_digest(signature.encode("utf-8", "replace"), expected.encode("ascii")):
        return None
    return visitor_id


def cookie_name(shop_id: int) -> str:
    # One cookie per shop keeps visitors from being correlated across tenants.
    return f"sa_vid_{shop_id}"
