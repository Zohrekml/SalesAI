import re
from urllib.parse import urlsplit

# A hostname label: alnum at both ends, hyphens inside, max 63 chars; at most 253 chars overall.
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)
_IPV6_RE = re.compile(r"^[0-9a-f:.]+$")


def normalize_origin(value: str) -> str | None:
    """Returns a canonical `scheme://host[:port]` origin, or None if the value is not a bare
    origin. Paths, queries, fragments, userinfo, wildcards and whitespace are rejected so an
    allowlist entry can never widen itself (e.g. `https://*`) or inject extra CSP directives."""
    if not isinstance(value, str) or len(value) > 255:
        return None
    try:
        parts = urlsplit(value.strip())
        port = parts.port
    except ValueError:
        return None

    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        return None

    hostname = parts.hostname.lower()
    if ":" in hostname:
        # IPv6 literal: urlsplit strips the brackets; keep them in the canonical form.
        if not _IPV6_RE.match(hostname):
            return None
        host = f"[{hostname}]"
    else:
        if not _HOSTNAME_RE.match(hostname):
            return None
        host = hostname

    default_port = 443 if parts.scheme == "https" else 80
    if port is not None and port != default_port:
        return f"{parts.scheme}://{host}:{port}"
    return f"{parts.scheme}://{host}"


def is_origin_allowed(
    origin: str | None, public_base_url: str, allowed_origins: list[str]
) -> bool:
    if not origin:
        return False
    candidate = normalize_origin(origin)
    if candidate is None:
        return False
    if candidate == normalize_origin(public_base_url):
        return True

    allowed = {normalize_origin(item) for item in allowed_origins}
    allowed.discard(None)
    return candidate in allowed
