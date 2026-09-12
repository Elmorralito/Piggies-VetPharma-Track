"""Count-sourced ledger adjustment rules (FR-6.2 / FR-6.3 / FR-6.4)."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.domain.counts.errors import (
    CountAdjustmentAuditError,
    CountStateConflictError,
    ZeroVarianceAdjustmentError,
)
from piggies_vetpharma_track.domain.counts.status import STATUS_CLOSED
from piggies_vetpharma_track.domain.counts.variance import derive_variance


def assert_can_adjust_closed_line(
    *,
    count_status: str,
    counted_qty: Decimal,
    expected_qty: Decimal | None,
    reason_code: str | None,
    approved_by_user_id: UUID | None,
    actor_user_id: UUID | None,
) -> Decimal:
    """Validate adjustment eligibility and return the non-zero variance.

    Adjustments are permitted only on closed counts through this authorized path.
    Variance == 0 is rejected before any ledger write.
    """
    if count_status != STATUS_CLOSED:
        raise CountStateConflictError(
            message="Adjustments require a closed inventory count",
            details={"current_status": count_status},
        )
    if expected_qty is None:
        raise CountStateConflictError(
            message="Closed count line is missing expected_qty snapshot",
        )

    variance = derive_variance(counted_qty=counted_qty, expected_qty=expected_qty)
    if variance == 0:
        raise ZeroVarianceAdjustmentError(
            details={
                "counted_qty": str(counted_qty),
                "expected_qty": str(expected_qty),
                "variance": "0",
            },
        )

    if not reason_code or not reason_code.strip():
        raise CountAdjustmentAuditError(
            details={"field": "reason_code"},
        )
    if approved_by_user_id is None:
        raise CountAdjustmentAuditError(
            details={"field": "approved_by_user_id"},
        )
    if actor_user_id is None:
        raise CountAdjustmentAuditError(
            details={"field": "actor_user_id"},
        )

    return variance
