"""Port: HTTP Idempotency-Key persistence (FR-9.1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class StoredIdempotentResponse:
    """Previously committed response for an Idempotency-Key."""

    payload_hash: str
    response_status: int
    response_body: dict[str, Any]


@dataclass(frozen=True, slots=True)
class SaveIdempotentResponseRequest:
    """Persist the first successful response for a key."""

    idempotency_key: str
    request_method: str
    request_path: str
    payload_hash: str
    response_status: int
    response_body: dict[str, Any]
    correlation_id: UUID | None = None


class IdempotencyStore(Protocol):
    """Lookup and store Idempotency-Key outcomes in the request Unit of Work."""

    def acquire_key_lock(self, *, tenant_id: UUID, idempotency_key: str) -> None:
        """Hold a transaction-scoped lock for this tenant key until commit/rollback."""

    def find(
        self,
        *,
        tenant_id: UUID,
        idempotency_key: str,
    ) -> StoredIdempotentResponse | None:
        """Return the stored response if this key was already committed."""

    def save(self, *, tenant_id: UUID, request: SaveIdempotentResponseRequest) -> None:
        """Insert the response for a new key (same transaction as the domain write)."""
