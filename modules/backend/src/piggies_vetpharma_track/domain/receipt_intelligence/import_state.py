"""Receipt-import state machine.

OCR, review, and approval may change only this workflow state. Authoritative
catalog, purchase-order, lot, and ledger writes happen in a later finalization
command, never on these transitions.
"""

from __future__ import annotations

from piggies_vetpharma_track.domain.receipt_intelligence.errors import IllegalImportTransitionError

STATE_UPLOADED = "uploaded"
STATE_EXTRACTING = "extracting"
STATE_NEEDS_REVIEW = "needs_review"
STATE_PENDING_APPROVAL = "pending_approval"
STATE_APPROVED_FOR_APPLY = "approved_for_apply"
STATE_FINALIZED = "finalized"
STATE_FAILED = "failed"
STATE_CANCELLED = "cancelled"
STATE_CANCELLED_BY_APPROVER = "cancelled_by_approver"

IMPORT_STATES: frozenset[str] = frozenset(
    {
        STATE_UPLOADED,
        STATE_EXTRACTING,
        STATE_NEEDS_REVIEW,
        STATE_PENDING_APPROVAL,
        STATE_APPROVED_FOR_APPLY,
        STATE_FINALIZED,
        STATE_FAILED,
        STATE_CANCELLED,
        STATE_CANCELLED_BY_APPROVER,
    }
)

# Permitted next states. ``finalized`` is terminal for this machine.
_TRANSITIONS: dict[str, frozenset[str]] = {
    STATE_UPLOADED: frozenset({STATE_EXTRACTING, STATE_CANCELLED}),
    STATE_EXTRACTING: frozenset({STATE_NEEDS_REVIEW, STATE_FAILED, STATE_CANCELLED}),
    STATE_NEEDS_REVIEW: frozenset(
        {STATE_PENDING_APPROVAL, STATE_EXTRACTING, STATE_CANCELLED, STATE_CANCELLED_BY_APPROVER}
    ),
    STATE_PENDING_APPROVAL: frozenset(
        {STATE_APPROVED_FOR_APPLY, STATE_NEEDS_REVIEW, STATE_CANCELLED, STATE_CANCELLED_BY_APPROVER}
    ),
    STATE_APPROVED_FOR_APPLY: frozenset({STATE_FINALIZED, STATE_NEEDS_REVIEW, STATE_CANCELLED_BY_APPROVER}),
    STATE_FINALIZED: frozenset(),
    STATE_FAILED: frozenset({STATE_EXTRACTING, STATE_CANCELLED}),
    STATE_CANCELLED: frozenset(),
    # Operator may reopen evidence or cancel/delete an approver-cancelled import.
    STATE_CANCELLED_BY_APPROVER: frozenset({STATE_EXTRACTING, STATE_CANCELLED}),
}


def assert_transition(current: str, target: str) -> None:
    """Raise when ``target`` is not a permitted successor of ``current``."""
    allowed = _TRANSITIONS.get(current)
    if allowed is None or target not in allowed:
        raise IllegalImportTransitionError(current=current, target=target)
