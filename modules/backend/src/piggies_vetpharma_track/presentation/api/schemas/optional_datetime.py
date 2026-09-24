"""Optional event timestamps that default to ``now(UTC)`` when omitted."""

from __future__ import annotations

from datetime import UTC, datetime


def resolve_event_time(value: datetime | None) -> datetime:
    """Return ``value`` when set; otherwise wall-clock ``now`` in UTC."""
    return value if value is not None else datetime.now(tz=UTC)
