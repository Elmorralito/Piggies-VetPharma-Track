"""SQLAlchemy Unit of Work wrapping a Session."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context


class SqlAlchemyUnitOfWork:
    """Commit/rollback (or flush-only) the request-scoped SQLAlchemy session.

    HTTP handlers use ``commit_mode=\"flush\"`` so Idempotency-Key + outbox rows
    can be written in the same transaction; the presentation layer commits.
    Persistence tests and workers keep the default ``commit`` mode.

    Call ``commit_durable()`` after intentional post-rollback writes that must
    survive when IdempotencyGate never reaches its success-path commit
    (e.g. failed ``scheduled_job_run`` rows).
    """

    def __init__(self, session: Session, *, commit_mode: str = "commit") -> None:
        if commit_mode not in {"commit", "flush"}:
            msg = f"unsupported commit_mode: {commit_mode}"
            raise ValueError(msg)
        self._session = session
        self._commit_mode = commit_mode

    def commit(self) -> None:
        """function commit."""
        if self._commit_mode == "flush":
            self._session.flush()
            return
        self._session.commit()

    def commit_durable(self) -> None:
        """Always ``session.commit()``, including under HTTP flush-only mode."""
        self._session.commit()

    def rollback(self) -> None:
        """function rollback."""
        self._session.rollback()

    def rebind_tenant_rls(self, tenant_id: UUID) -> None:
        """Re-apply RLS after rollback (``SET LOCAL`` is transaction-scoped)."""
        set_tenant_rls_context(self._session, tenant_id)
