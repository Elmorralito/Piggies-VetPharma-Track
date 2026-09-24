"""SQLAlchemy outbox writer (FR-9.2 / NFR-7.1)."""

from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.infrastructure.observability.request_context import (
    get_correlation_uuid,
    get_idempotency_key,
)
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import (
    OUTBOX_STATUS_PENDING,
    OutboxEvent,
)


def _resolve_correlation_id(explicit: UUID | None) -> UUID | None:
    return explicit if explicit is not None else get_correlation_uuid()


def _resolve_idempotency_key(explicit: str | None) -> str | None:
    if explicit is not None and explicit.strip():
        return explicit.strip()
    return get_idempotency_key()


class SqlAlchemyOutboxWriter:
    """Insert pending outbox rows into the caller's session (no commit)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, *, tenant_id: UUID, request: OutboxAppendRequest) -> UUID:
        """function append."""
        event_id = request.event_id or uuid.uuid4()
        self._session.add(
            OutboxEvent(
                tenant_id=tenant_id,
                id=event_id,
                event_type=request.event_type,
                aggregate_type=request.aggregate_type,
                aggregate_id=request.aggregate_id,
                correlation_id=_resolve_correlation_id(request.correlation_id),
                idempotency_key=_resolve_idempotency_key(request.idempotency_key),
                payload=request.payload,
                publish_status=OUTBOX_STATUS_PENDING,
                attempt_count=0,
            )
        )
        self._session.flush()
        return event_id

    def emit(
        self,
        *,
        tenant_id: UUID,
        event_type: str,
        aggregate_type: str,
        aggregate_id: UUID,
        payload: dict[str, Any],
        correlation_id: UUID | None = None,
        idempotency_key: str | None = None,
    ) -> UUID:
        """Convenience wrapper for repository call sites."""
        return self.append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                payload=payload,
                correlation_id=correlation_id,
                idempotency_key=idempotency_key,
            ),
        )


def emit_outbox(
    session: Session,
    *,
    tenant_id: UUID,
    event_type: str,
    aggregate_type: str,
    aggregate_id: UUID,
    payload: dict[str, Any],
    correlation_id: UUID | None = None,
    idempotency_key: str | None = None,
) -> UUID:
    """Module-level helper used by persistence adapters."""
    return SqlAlchemyOutboxWriter(session).emit(
        tenant_id=tenant_id,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=payload,
        correlation_id=correlation_id,
        idempotency_key=idempotency_key,
    )
