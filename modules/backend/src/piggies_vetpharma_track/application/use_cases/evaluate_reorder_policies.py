"""Evaluate reorder policies and create deduplicated drafts (FR-7.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.reorder_policy_evaluator import (
    EvaluateReorderPoliciesRequest,
    EvaluateReorderPoliciesResult,
    ReorderPolicyEvaluator,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class EvaluateReorderPoliciesCommand:
    """Trigger one tenant reorder evaluation."""

    started_at: datetime


class EvaluateReorderPoliciesHandler:
    """Run evaluation inside a Unit of Work; record failed job runs on error."""

    def __init__(self, *, evaluator: ReorderPolicyEvaluator, uow: UnitOfWork) -> None:
        self._evaluator = evaluator
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: EvaluateReorderPoliciesCommand,
    ) -> EvaluateReorderPoliciesResult:
        try:
            result = self._evaluator.evaluate(
                tenant_id=tenant_id,
                request=EvaluateReorderPoliciesRequest(started_at=command.started_at),
            )
            self._uow.commit()
        except Exception as exc:
            self._uow.rollback()
            self._evaluator.record_failure(
                tenant_id=tenant_id,
                started_at=command.started_at,
                error_message=str(exc),
            )
            # Durable: HTTP flush-only UoW + IdempotencyGate skip commit on raise.
            self._uow.commit_durable()
            raise
        return result
