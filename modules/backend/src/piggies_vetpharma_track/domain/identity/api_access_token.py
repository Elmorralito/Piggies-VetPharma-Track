"""Personal API access tokens. The plaintext secret exists only at creation."""

from __future__ import annotations

import hashlib
import hmac
import secrets

TOKEN_PREFIX = "vpt_"
DEFAULT_EXPIRES_IN_DAYS = 90
MIN_EXPIRES_IN_DAYS = 1
MAX_EXPIRES_IN_DAYS = 365
MAX_ACTIVE_TOKENS = 10
_VISIBLE_PREFIX_LENGTH = 12
_DUMMY_HASH = "0" * 64


def is_api_access_token(token: str) -> bool:
    """True when the bearer value uses the personal-token prefix."""
    return token.startswith(TOKEN_PREFIX) and len(token) > len(TOKEN_PREFIX) + 20


def mint_api_access_token() -> tuple[str, str, str]:
    """Return (plaintext, visible prefix, sha256 hex). Callers must not persist the plaintext."""
    secret = TOKEN_PREFIX + secrets.token_urlsafe(32)
    return secret, secret[:_VISIBLE_PREFIX_LENGTH], hash_api_access_token(secret)


def hash_api_access_token(secret: str) -> str:
    """SHA-256 hex of the full secret, including its prefix."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def api_token_hash_matches(stored_hash: str | None, presented_hash: str) -> bool:
    """Constant-time compare. A missing row still does the compare against a dummy hash."""
    return hmac.compare_digest(stored_hash or _DUMMY_HASH, presented_hash)
