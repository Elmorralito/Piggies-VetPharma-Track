"""Physical counts: variances, close immutability, and audited adjustments."""

from piggies_vetpharma_track.domain.counts.adjustment import assert_can_adjust_closed_line
from piggies_vetpharma_track.domain.counts.errors import (
    AdjustmentLotUnavailableError,
    CountAdjustmentAuditError,
    CountDistinctApproverRequiredError,
    CountDomainError,
    CountLineAlreadyAdjustedError,
    CountNotFoundError,
    CountStateConflictError,
    VarianceWithinToleranceError,
    ZeroVarianceAdjustmentError,
)
from piggies_vetpharma_track.domain.counts.policy import (
    is_within_tolerance,
    requires_distinct_approver,
)
from piggies_vetpharma_track.domain.counts.status import (
    COUNT_STATUSES,
    STATUS_CLOSED,
    STATUS_OPEN,
    assert_can_close,
    assert_can_edit_lines,
    next_status_on_close,
)
from piggies_vetpharma_track.domain.counts.variance import derive_variance

__all__ = [
    "COUNT_STATUSES",
    "STATUS_CLOSED",
    "STATUS_OPEN",
    "AdjustmentLotUnavailableError",
    "CountAdjustmentAuditError",
    "CountDistinctApproverRequiredError",
    "CountDomainError",
    "CountLineAlreadyAdjustedError",
    "CountNotFoundError",
    "CountStateConflictError",
    "VarianceWithinToleranceError",
    "ZeroVarianceAdjustmentError",
    "assert_can_adjust_closed_line",
    "assert_can_close",
    "assert_can_edit_lines",
    "derive_variance",
    "is_within_tolerance",
    "next_status_on_close",
    "requires_distinct_approver",
]
