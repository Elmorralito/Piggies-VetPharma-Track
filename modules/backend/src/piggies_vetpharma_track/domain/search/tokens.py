"""Tokenize free-text search queries and detect exact UUIDs."""

from __future__ import annotations

import re
from uuid import UUID

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def split_search_tokens(raw: str) -> tuple[str, ...]:
    """Split ``raw`` on whitespace into non-empty tokens."""
    return tuple(part for part in re.split(r"\s+", raw.strip()) if part)


def parse_uuid_token(token: str) -> UUID | None:
    """Return a UUID when ``token`` is an exact UUID string; otherwise ``None``."""
    if not _UUID_RE.match(token):
        return None
    try:
        return UUID(token)
    except ValueError:
        return None
