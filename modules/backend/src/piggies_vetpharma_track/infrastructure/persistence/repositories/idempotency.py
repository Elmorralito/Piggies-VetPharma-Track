"""SQLAlchemy Idempotency-Key store (FR-9.1)."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.idempotency import (
    SaveIdempotentResponseRequest,
    StoredIdempotentResponse,
)
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import IdempotencyRecord


class SqlAlchemyIdempotencyStore:
    """Persist and replay Idempotency-Key responses in the request session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def find(
        self,
        *,
        tenant_id: UUID,
        idempotency_key: str,
    ) -> StoredIdempotentResponse | None:
        row = self._session.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.tenant_id == tenant_id,
                IdempotencyRecord.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        return StoredIdempotentResponse(
            payload_hash=row.payload_hash,
            response_status=row.response_status,
            response_body=dict(row.response_body),
        )

    def save(self, *, tenant_id: UUID, request: SaveIdempotentResponseRequest) -> None:
        self._session.add(
            IdempotencyRecord(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                idempotency_key=request.idempotency_key,
                request_method=request.request_method,
                request_path=request.request_path,
                payload_hash=request.payload_hash,
                response_status=request.response_status,
                response_body=request.response_body,
            )
        )
        self._session.flush()
