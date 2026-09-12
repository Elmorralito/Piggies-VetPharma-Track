"""Worker entrypoint for reorder-policy evaluation (FR-7.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.evaluate_reorder_policies import (
    EvaluateReorderPoliciesCommand,
    EvaluateReorderPoliciesHandler,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.reorder_policy_evaluator import (
    SqlAlchemyReorderPolicyEvaluator,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork


@dataclass(frozen=True, slots=True)
class TenantEvalOutcome:
    tenant_id: UUID
    status: str
    job_run_id: UUID | None
    drafts_created: int
    error_message: str | None = None


def run_reorder_policy_eval_for_tenant(
    *,
    session: Session,
    tenant_id: UUID,
    started_at: datetime | None = None,
) -> TenantEvalOutcome:
    """Run one tenant evaluation using the request-scoped session."""
    handler = EvaluateReorderPoliciesHandler(
        evaluator=SqlAlchemyReorderPolicyEvaluator(session),
        uow=SqlAlchemyUnitOfWork(session),
    )
    command = EvaluateReorderPoliciesCommand(
        started_at=started_at or datetime.now(tz=UTC),
    )
    try:
        result = handler.handle(tenant_id=tenant_id, command=command)
        return TenantEvalOutcome(
            tenant_id=tenant_id,
            status=result.status,
            job_run_id=result.job_run_id,
            drafts_created=len(result.drafts_created),
        )
    except Exception as exc:
        return TenantEvalOutcome(
            tenant_id=tenant_id,
            status="failed",
            job_run_id=None,
            drafts_created=0,
            error_message=str(exc),
        )


def run_reorder_policy_eval_all_tenants(
    *,
    session_factory: sessionmaker[Session],
) -> list[TenantEvalOutcome]:
    """Iterate active tenants and evaluate each in its own session/transaction."""
    listing = session_factory()
    try:
        tenant_ids = list(
            listing.execute(select(Tenant.id).where(Tenant.is_active.is_(True)).order_by(Tenant.id)).scalars()
        )
    finally:
        listing.close()

    outcomes: list[TenantEvalOutcome] = []
    for tenant_id in tenant_ids:
        session = session_factory()
        try:
            outcomes.append(run_reorder_policy_eval_for_tenant(session=session, tenant_id=tenant_id))
        finally:
            session.close()
    return outcomes
