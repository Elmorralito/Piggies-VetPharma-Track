"""Receipt Intelligence domain: import state and PDF evidence checks."""

from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    IMPORT_STATES,
    STATE_APPROVED_FOR_APPLY,
    STATE_CANCELLED,
    STATE_CANCELLED_BY_APPROVER,
    STATE_EXTRACTING,
    STATE_FAILED,
    STATE_FINALIZED,
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
    STATE_UPLOADED,
    assert_transition,
)

__all__ = [
    "IMPORT_STATES",
    "STATE_APPROVED_FOR_APPLY",
    "STATE_CANCELLED",
    "STATE_CANCELLED_BY_APPROVER",
    "STATE_EXTRACTING",
    "STATE_FAILED",
    "STATE_FINALIZED",
    "STATE_NEEDS_REVIEW",
    "STATE_PENDING_APPROVAL",
    "STATE_UPLOADED",
    "assert_transition",
]
