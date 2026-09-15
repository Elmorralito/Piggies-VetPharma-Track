"""HTTP Idempotency-Key gate for state-changing routes (FR-9.1)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.idempotency import (
    SaveIdempotentResponseRequest,
    StoredIdempotentResponse,
)
from piggies_vetpharma_track.domain.platform import (
    IdempotencyKeyConflictError,
    IdempotencyKeyMissingError,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.idempotency import (
    SqlAlchemyIdempotencyStore,
)

IDEMPOTENCY_HEADER = "Idempotency-Key"


def payload_hash(payload: Any) -> str:
    """Stable SHA-256 of a JSON-serializable request payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def require_idempotency_key(request: Request) -> str:
    """Extract a non-empty Idempotency-Key or raise."""
    raw = request.headers.get(IDEMPOTENCY_HEADER)
    if raw is None or not raw.strip():
        raise IdempotencyKeyMissingError()
    return raw.strip()


class IdempotencyGate:
    """Replay or record Idempotency-Key outcomes in the request session."""

    def __init__(
        self,
        *,
        session: Session,
        tenant_id: UUID,
        request: Request,
        idempotency_key: str,
    ) -> None:
        self._session = session
        self._tenant_id = tenant_id
        self._request = request
        self._key = idempotency_key
        self._store = SqlAlchemyIdempotencyStore(session)

    def run(
        self,
        *,
        payload: Any,
        execute: Callable[[], tuple[int, BaseModel | dict[str, Any]]],
    ) -> Any:
        """Execute once; identical retries return the stored response without re-running."""
        digest = payload_hash(payload)
        existing = self._store.find(tenant_id=self._tenant_id, idempotency_key=self._key)
        if existing is not None:
            if existing.payload_hash != digest:
                raise IdempotencyKeyConflictError(
                    details={"idempotency_key": self._key},
                )
            return JSONResponse(status_code=existing.response_status, content=existing.response_body)

        status_code, body = execute()
        body_dict = body.model_dump(mode="json") if isinstance(body, BaseModel) else body
        self._store.save(
            tenant_id=self._tenant_id,
            request=SaveIdempotentResponseRequest(
                idempotency_key=self._key,
                request_method=self._request.method,
                request_path=self._request.url.path,
                payload_hash=digest,
                response_status=status_code,
                response_body=body_dict,
            ),
        )
        self._session.commit()
        if isinstance(body, BaseModel):
            return body
        return JSONResponse(status_code=status_code, content=body_dict)

    def replay_or_none(self, *, payload: Any) -> StoredIdempotentResponse | None:
        """Return stored response if this key already completed; else None."""
        digest = payload_hash(payload)
        existing = self._store.find(tenant_id=self._tenant_id, idempotency_key=self._key)
        if existing is None:
            return None
        if existing.payload_hash != digest:
            raise IdempotencyKeyConflictError(details={"idempotency_key": self._key})
        return existing
