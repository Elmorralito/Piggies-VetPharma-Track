"""Port: append domain events to the transactional outbox."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class OutboxAppendRequest:
    """One outbox row written in the same Unit of Work as a domain change."""

    event_type: str
    aggregate_type: str
    aggregate_id: UUID
    payload: dict[str, Any]
    correlation_id: UUID | None = None
    idempotency_key: str | None = None
    event_id: UUID | None = None


class OutboxWriter(Protocol):
    """Persist typed outbox events sharing the caller's transaction."""

    def append(self, *, tenant_id: UUID, request: OutboxAppendRequest) -> UUID:
        """Insert a pending outbox row; return its id (stable for consumer dedupe)."""
