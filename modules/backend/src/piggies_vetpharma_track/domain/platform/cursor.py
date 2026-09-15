"""Opaque cursor encoding for forward pagination (FR-9.3).

Cursors are URL-safe base64 of a sorted JSON object. Callers own the sort-key
schema; this module only round-trips opaque tokens without framework deps.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping


class CursorDecodeError(ValueError):
    """Raised when a client-supplied cursor cannot be decoded."""


def encode_cursor(parts: Mapping[str, str]) -> str:
    """Encode sort-key parts into an opaque cursor string."""
    payload = json.dumps(dict(parts), separators=(",", ":"), sort_keys=True)
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> dict[str, str]:
    """Decode an opaque cursor back into string sort-key parts."""
    cleaned = cursor.strip()
    if not cleaned:
        raise CursorDecodeError("cursor must be non-empty")
    padding = "=" * (-len(cleaned) % 4)
    try:
        raw = base64.urlsafe_b64decode(cleaned + padding)
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise CursorDecodeError("cursor is not a valid opaque token") from exc
    if not isinstance(data, dict) or not data:
        raise CursorDecodeError("cursor payload must be a non-empty object")
    out: dict[str, str] = {}
    for key, value in data.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise CursorDecodeError("cursor keys and values must be strings")
        out[key] = value
    return out
