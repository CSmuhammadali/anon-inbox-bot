"""Token and opaque-identifier helpers.

Two kinds of identifiers exist in this project:

``public_token``
    The value that ends up in a shareable deep link. It must be unguessable,
    because knowing it means being able to write to that inbox.

``public_id``
    An opaque handle for a row (message, conversation, report) used in callback
    data. It never reveals an internal database id, and every use is authorized
    server-side against the acting user.
"""

from __future__ import annotations

import hmac
import re
import secrets

PUBLIC_ID_BYTES = 12
_REF_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")


def generate_public_token(nbytes: int = 12) -> str:
    """Cryptographically secure, URL-safe token (>= 96 bits of entropy by default)."""
    return secrets.token_urlsafe(max(8, nbytes))


def generate_public_id() -> str:
    return secrets.token_urlsafe(PUBLIC_ID_BYTES)


def is_valid_public_ref(value: object) -> bool:
    """Validate anything arriving from the client side (deep links, callback data)."""
    return isinstance(value, str) and _REF_RE.fullmatch(value) is not None


def secure_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)


def mask(value: object, keep: int = 2) -> str:
    """Render an identifier for admin/debug output without printing it in full."""
    text = str(value)
    if len(text) <= keep:
        return "*" * len(text)
    return f"{text[:keep]}{'*' * (len(text) - keep)}"
