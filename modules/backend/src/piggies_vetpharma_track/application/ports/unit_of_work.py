"""Unit of Work boundary for multi-write commands."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID


class UnitOfWork(Protocol):
    """Commit or roll back the active persistence session."""

    def commit(self) -> None:
        """Persist flushed changes (HTTP may flush-only until the gate commits)."""

    def commit_durable(self) -> None:
        """Always end the database transaction with a real commit.

        Required after intentional post-rollback writes (e.g. failed
        ``scheduled_job_run``) when the surrounding UoW is flush-only for
        HTTP idempotency — IdempotencyGate never commits the error path.
        """

    def rollback(self) -> None:
        """Discard uncommitted changes."""

    def rebind_tenant_rls(self, tenant_id: UUID) -> None:
        """Re-apply RLS after a durable commit (``SET LOCAL`` is transaction-scoped)."""
