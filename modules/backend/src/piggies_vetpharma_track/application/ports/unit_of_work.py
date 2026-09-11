"""Unit of Work boundary for multi-write commands."""

from __future__ import annotations

from typing import Protocol


class UnitOfWork(Protocol):
    """Commit or roll back the active persistence session."""

    def commit(self) -> None:
        """Persist flushed changes."""

    def rollback(self) -> None:
        """Discard uncommitted changes."""
