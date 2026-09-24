"""SQLAlchemy Idempotency-Key store (FR-9.1)."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.idempotency import (
    SaveIdempotentResponseRequest,
    StoredIdempotentResponse,
)
from piggies_vetpharma_track.infrastructure.observability.request_context import get_correlation_uuid
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import IdempotencyRecord

_IDEMPOTENCY_KEY_UNIQUE = "uq_idempotency_record_tenant_key"


class SqlAlchemyIdempotencyStore:
    """Persist and replay Idempotency-Key responses in the request session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def acquire_key_lock(self, *, tenant_id: UUID, idempotency_key: str) -> None:
        """Serialize concurrent handlers for the same tenant Idempotency-Key."""
        # Two-int advisory lock: held until this transaction commits or rolls back.
        self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(CAST(:tenant_id AS text)), hashtext(:idempotency_key))"),
            {"tenant_id": str(tenant_id), "idempotency_key": idempotency_key},
        )

    def find(
        self,
        *,
        tenant_id: UUID,
        idempotency_key: str,
    ) -> StoredIdempotentResponse | None:
        """function find."""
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
        """function save."""
        self._session.add(
            IdempotencyRecord(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                idempotency_key=request.idempotency_key,
                correlation_id=request.correlation_id or get_correlation_uuid(),
                request_method=request.request_method,
                request_path=request.request_path,
                payload_hash=request.payload_hash,
                response_status=request.response_status,
                response_body=request.response_body,
            )
        )
        self._session.flush()

    @staticmethod
    def is_key_conflict(exc: BaseException) -> bool:
        """True when flush/commit hit the tenant+key unique constraint."""
        return _IDEMPOTENCY_KEY_UNIQUE in str(getattr(exc, "orig", exc))
