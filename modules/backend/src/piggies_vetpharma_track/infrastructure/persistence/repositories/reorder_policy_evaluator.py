"""SQLAlchemy adapter: hourly reorder evaluation with draft dedupe (FR-7.4)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.reorder_policy_evaluator import (
    DraftRequestEvent,
    EvaluateReorderPoliciesRequest,
    EvaluateReorderPoliciesResult,
)
from piggies_vetpharma_track.domain.replenishment import (
    STATUS_DRAFT,
    derive_reorder_point,
    is_reorder_breached,
    suggested_replenishment_qty,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.platform import (
    JOB_STATUS_FAILED,
    JOB_STATUS_SUCCEEDED,
    ScheduledJobRun,
)
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
    ReplenishmentRequest,
    StockPolicy,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox

JOB_NAME_REORDER_POLICY_EVAL = "reorder_policy_eval"


class SqlAlchemyReorderPolicyEvaluator:
    """Create at most one draft per breached policy; never approve or dispatch."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def evaluate(
        self,
        *,
        tenant_id: UUID,
        request: EvaluateReorderPoliciesRequest,
    ) -> EvaluateReorderPoliciesResult:
        """function evaluate."""
        policies = (
            self._session.execute(
                select(StockPolicy)
                .where(
                    StockPolicy.tenant_id == tenant_id,
                    StockPolicy.is_active.is_(True),
                )
                .order_by(StockPolicy.id.asc())
            )
            .scalars()
            .all()
        )

        created, skipped = self._create_drafts_for_breached_policies(
            tenant_id=tenant_id,
            policies=policies,
        )
        finished_at = datetime.now(tz=UTC)
        job_run_id = uuid.uuid4()
        self._session.add(
            ScheduledJobRun(
                tenant_id=tenant_id,
                id=job_run_id,
                job_name=JOB_NAME_REORDER_POLICY_EVAL,
                status=JOB_STATUS_SUCCEEDED,
                started_at=request.started_at,
                finished_at=finished_at,
                alerts_emitted=len(created),
                alerts_skipped=skipped,
            )
        )
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="replenishment.evaluated",
            aggregate_type="scheduled_job_run",
            aggregate_id=job_run_id,
            payload={
                "job_run_id": str(job_run_id),
                "drafts_created": [str(event.request_id) for event in created],
                "drafts_skipped_duplicate": skipped,
                "policies_evaluated": len(policies),
            },
        )
        return EvaluateReorderPoliciesResult(
            job_run_id=job_run_id,
            drafts_created=tuple(created),
            drafts_skipped_duplicate=skipped,
            policies_evaluated=len(policies),
            status=JOB_STATUS_SUCCEEDED,
        )

    def _create_drafts_for_breached_policies(
        self,
        *,
        tenant_id: UUID,
        policies: Sequence[StockPolicy],
    ) -> tuple[list[DraftRequestEvent], int]:
        """Insert draft requests for breached policies; return (created, skipped)."""
        created: list[DraftRequestEvent] = []
        skipped = 0
        on_hand_by_key = self._batch_stock_on_hand(
            tenant_id=tenant_id,
            keys=[(policy.item_id, policy.bin_id) for policy in policies],
        )
        for policy in policies:
            on_hand = on_hand_by_key.get((policy.item_id, policy.bin_id), Decimal("0"))
            event, was_duplicate = self._insert_draft_if_breached(
                tenant_id=tenant_id,
                policy=policy,
                on_hand=on_hand,
            )
            if event is not None:
                created.append(event)
            elif was_duplicate:
                skipped += 1
        return created, skipped

    def _insert_draft_if_breached(
        self,
        *,
        tenant_id: UUID,
        policy: StockPolicy,
        on_hand: Decimal,
    ) -> tuple[DraftRequestEvent | None, bool]:
        """Return ``(event, was_duplicate)`` for a breached policy (or neither)."""
        reorder_point = derive_reorder_point(
            average_daily_demand=policy.average_daily_demand,
            lead_time_days=policy.lead_time_days,
            safety_stock=policy.safety_stock,
        )
        if not is_reorder_breached(stock_on_hand=on_hand, reorder_point=reorder_point):
            return None, False
        suggested = suggested_replenishment_qty(
            stock_on_hand=on_hand,
            average_daily_demand=policy.average_daily_demand,
            lead_time_days=policy.lead_time_days,
            safety_stock=policy.safety_stock,
        )
        request_id = uuid.uuid4()
        stmt = (
            insert(ReplenishmentRequest)
            .values(
                tenant_id=tenant_id,
                id=request_id,
                stock_policy_id=policy.id,
                status=STATUS_DRAFT,
                version=1,
                suggested_qty=suggested,
                quantity_uom=policy.quantity_uom,
            )
            .on_conflict_do_nothing(
                index_elements=["tenant_id", "stock_policy_id"],
                index_where=text("status = 'draft'"),
            )
            .returning(ReplenishmentRequest.id)
        )
        inserted_id = self._session.execute(stmt).scalar_one_or_none()
        if inserted_id is None:
            return None, True
        return (
            DraftRequestEvent(
                request_id=inserted_id,
                stock_policy_id=policy.id,
                item_id=policy.item_id,
                bin_id=policy.bin_id,
            ),
            False,
        )

    def record_failure(
        self,
        *,
        tenant_id: UUID,
        started_at: datetime,
        error_message: str,
    ) -> UUID:
        """function record_failure."""
        job_run_id = uuid.uuid4()
        finished_at = datetime.now(tz=UTC)
        self._session.add(
            ScheduledJobRun(
                tenant_id=tenant_id,
                id=job_run_id,
                job_name=JOB_NAME_REORDER_POLICY_EVAL,
                status=JOB_STATUS_FAILED,
                started_at=started_at,
                finished_at=finished_at,
                alerts_emitted=0,
                alerts_skipped=0,
                error_message=error_message[:2000],
            )
        )
        self._session.flush()
        return job_run_id

    def _stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        bin_id: UUID,
    ) -> Decimal:
        return self._batch_stock_on_hand(
            tenant_id=tenant_id,
            keys=[(item_id, bin_id)],
        ).get((item_id, bin_id), Decimal("0"))

    def _batch_stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        keys: list[tuple[UUID, UUID]],
    ) -> dict[tuple[UUID, UUID], Decimal]:
        """One grouped SUM for all (item_id, bin_id) policy keys."""
        if not keys:
            return {}
        item_ids = list({item_id for item_id, _ in keys})
        bin_ids = list({bin_id for _, bin_id in keys})
        key_set = set(keys)
        rows = self._session.execute(
            select(
                InputTransaction.item_id,
                InputTransaction.bin_id,
                func.coalesce(func.sum(InputTransaction.quantity), 0),
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.item_id.in_(item_ids),
                InputTransaction.bin_id.in_(bin_ids),
            )
            .group_by(InputTransaction.item_id, InputTransaction.bin_id)
        ).all()
        return {
            (item_id, bin_id): Decimal(str(total)) for item_id, bin_id, total in rows if (item_id, bin_id) in key_set
        }
