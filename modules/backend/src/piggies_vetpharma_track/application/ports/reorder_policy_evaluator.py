"""Port: evaluate reorder policies and emit deduplicated drafts (FR-7.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DraftRequestEvent:
    """One newly inserted draft replenishment request."""

    request_id: UUID
    stock_policy_id: UUID
    item_id: UUID
    bin_id: UUID


@dataclass(frozen=True, slots=True)
class EvaluateReorderPoliciesRequest:
    """Run one tenant evaluation of active stock policies."""

    started_at: datetime


@dataclass(frozen=True, slots=True)
class EvaluateReorderPoliciesResult:
    """Outcome of a reorder-policy evaluation job."""

    job_run_id: UUID
    drafts_created: tuple[DraftRequestEvent, ...]
    drafts_skipped_duplicate: int
    policies_evaluated: int
    status: str


class ReorderPolicyEvaluator(Protocol):
    """Compare derived stock to policies; never auto-approve or dispatch."""

    def evaluate(
        self,
        *,
        tenant_id: UUID,
        request: EvaluateReorderPoliciesRequest,
    ) -> EvaluateReorderPoliciesResult:
        """Create deduplicated drafts for breached policies."""

    def record_failure(
        self,
        *,
        tenant_id: UUID,
        started_at: datetime,
        error_message: str,
    ) -> UUID:
        """Persist a failed job run after the caller's Unit of Work rolls back."""
