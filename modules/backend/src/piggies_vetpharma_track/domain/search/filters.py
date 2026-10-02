"""Structured date filters for global search (``created:>=…``, ``deleted:<…``)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

DateField = Literal["created_at", "deleted_at"]
DateOp = Literal[">=", "<=", ">", "<", "="]

_FIELD_ALIASES: dict[str, DateField] = {
    "created": "created_at",
    "created_at": "created_at",
    "deleted": "deleted_at",
    "deleted_at": "deleted_at",
}

_OPS: tuple[str, ...] = (">=", "<=", "==", ">", "<", "=")

_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True, slots=True)
class DateBound:
    """One comparison against ``created_at`` or ``deleted_at``."""

    field: DateField
    op: DateOp
    instant: datetime


@dataclass(frozen=True, slots=True)
class DeletedPresence:
    """``deleted:true`` / ``deleted:false`` presence filter (no timestamp)."""

    want_deleted: bool


def _parse_instant(raw: str, *, op: DateOp) -> datetime | None:  # pylint: disable=too-many-return-statements
    """Parse a date or datetime; date-only ``<=`` uses end-of-day UTC."""
    text = raw.strip()
    if not text:
        return None

    if _DATE_ONLY_RE.match(text):
        try:
            day = date.fromisoformat(text)
        except ValueError:
            return None
        start = datetime.combine(day, time.min, tzinfo=UTC)
        if op == "<=":
            return datetime.combine(day, time(23, 59, 59, 999999), tzinfo=UTC)
        if op == ">":
            return start + timedelta(days=1)
        return start

    normalized = text.replace("Z", "+00:00").replace("z", "+00:00").replace(" ", "T", 1)
    try:
        instant = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return instant.astimezone(UTC)


def _split_op(rest: str) -> tuple[DateOp, str]:
    for candidate in _OPS:
        if rest.startswith(candidate):
            op: DateOp = "=" if candidate == "==" else candidate  # type: ignore[assignment]
            return op, rest[len(candidate) :]
    return "=", rest


def parse_date_filter_token(  # pylint: disable=too-many-return-statements
    token: str,
) -> DateBound | DeletedPresence | None:
    """Parse ``created:>=2024-01-01``, ``deleted_at<2025-01-01``, or ``deleted:true``."""
    lower = token.lower()
    for alias, field in sorted(_FIELD_ALIASES.items(), key=lambda item: -len(item[0])):
        rest: str | None = None
        if lower.startswith(f"{alias}:"):
            rest = token[len(alias) + 1 :]
        elif lower.startswith(alias) and len(token) > len(alias) and token[len(alias)] in "><=":
            rest = token[len(alias) :]
        if rest is None:
            continue

        trimmed = rest.strip()
        if not trimmed:
            return None

        if field == "deleted_at" and trimmed.lower() in {"true", "yes", "1"}:
            return DeletedPresence(want_deleted=True)
        if field == "deleted_at" and trimmed.lower() in {"false", "no", "0", "null", "none"}:
            return DeletedPresence(want_deleted=False)

        op, value = _split_op(trimmed)
        instant = _parse_instant(value, op=op)
        if instant is None:
            return None
        return DateBound(field=field, op=op, instant=instant)
    return None
