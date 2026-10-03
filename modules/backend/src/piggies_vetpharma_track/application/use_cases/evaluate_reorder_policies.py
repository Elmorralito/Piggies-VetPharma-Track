"""Evaluate reorder policies and create deduplicated drafts (FR-7.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.reorder_policy_evaluator import (
    EvaluateReorderPoliciesRequest,
    EvaluateReorderPoliciesResult,
    ReorderPolicyEvaluator,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import REPLENISHMENT_MANAGE


class _TenantLedgerAuthorizer(Protocol):
    """Authorizer that gates reorder evaluation on any-site ledger write."""

    def assert_any_site_ledger_write(self, context: AuthContext, permission: str | None = None) -> None:
        """Require ledger-write permission at some site."""


@dataclass(frozen=True, slots=True)
class EvaluateReorderPoliciesCommand:
    """Trigger one tenant reorder evaluation."""

    started_at: datetime


class EvaluateReorderPoliciesHandler:
    """Run evaluation inside a Unit of Work; record failed job runs on error.

    HTTP callers pass ``authorizer`` + ``context``. Workers omit ``authorizer``
    (trusted service path).
    """

    def __init__(
        self,
        *,
        evaluator: ReorderPolicyEvaluator,
        uow: UnitOfWork,
        authorizer: _TenantLedgerAuthorizer | None = None,
    ) -> None:
        self._evaluator = evaluator
        self._uow = uow
        self._authorizer = authorizer

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: EvaluateReorderPoliciesCommand,
        context: AuthContext | None = None,
    ) -> EvaluateReorderPoliciesResult:
        """function handle."""
        if self._authorizer is not None:
            if context is None:
                msg = "AuthContext is required when authorizer is configured"
                raise ValueError(msg)
            self._authorizer.assert_any_site_ledger_write(
                context,
                REPLENISHMENT_MANAGE,
            )
        try:
            result = self._evaluator.evaluate(
                tenant_id=tenant_id,
                request=EvaluateReorderPoliciesRequest(started_at=command.started_at),
            )
            self._uow.commit()
        except Exception as exc:
            self._uow.rollback()
            rebind = getattr(self._uow, "rebind_tenant_rls", None)
            if callable(rebind):
                rebind(tenant_id)
            safe_message = f"{type(exc).__name__}: evaluation failed"
            self._evaluator.record_failure(
                tenant_id=tenant_id,
                started_at=command.started_at,
                error_message=safe_message,
            )
            # Durable: HTTP flush-only UoW + IdempotencyGate skip commit on raise.
            self._uow.commit_durable()
            raise
        return result
