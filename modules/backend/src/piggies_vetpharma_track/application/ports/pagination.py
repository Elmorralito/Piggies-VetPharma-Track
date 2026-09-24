"""Shared pagination request/result types (FR-9.3)."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200


@dataclass(frozen=True, slots=True)
class PageRequest:
    """Forward-only opaque cursor page request."""

    limit: int = DEFAULT_PAGE_LIMIT
    cursor: str | None = None

    def clamped_limit(self) -> int:
        """function clamped_limit."""
        if self.limit < 1:
            return 1
        return min(self.limit, MAX_PAGE_LIMIT)


@dataclass(frozen=True, slots=True)
class PageResult[T]:
    """One page of items plus an optional opaque next cursor."""

    items: tuple[T, ...]
    next_cursor: str | None
