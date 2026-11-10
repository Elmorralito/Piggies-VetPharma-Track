"""Receipt-import state machine."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.receipt_intelligence.errors import IllegalImportTransitionError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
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

_LEGAL: tuple[tuple[str, str], ...] = (
    (STATE_UPLOADED, STATE_EXTRACTING),
    (STATE_UPLOADED, STATE_CANCELLED),
    (STATE_EXTRACTING, STATE_NEEDS_REVIEW),
    (STATE_EXTRACTING, STATE_FAILED),
    (STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL),
    (STATE_NEEDS_REVIEW, STATE_EXTRACTING),
    (STATE_NEEDS_REVIEW, STATE_CANCELLED),
    (STATE_NEEDS_REVIEW, STATE_CANCELLED_BY_APPROVER),
    (STATE_PENDING_APPROVAL, STATE_APPROVED_FOR_APPLY),
    (STATE_PENDING_APPROVAL, STATE_NEEDS_REVIEW),
    (STATE_PENDING_APPROVAL, STATE_CANCELLED),
    (STATE_PENDING_APPROVAL, STATE_CANCELLED_BY_APPROVER),
    (STATE_APPROVED_FOR_APPLY, STATE_FINALIZED),
    (STATE_APPROVED_FOR_APPLY, STATE_NEEDS_REVIEW),
    (STATE_APPROVED_FOR_APPLY, STATE_CANCELLED_BY_APPROVER),
    (STATE_FAILED, STATE_EXTRACTING),
    (STATE_FAILED, STATE_CANCELLED),
)


@pytest.mark.parametrize(("current", "target"), _LEGAL)
def test_legal_transitions(current: str, target: str) -> None:
    assert_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (STATE_UPLOADED, STATE_FINALIZED),
        (STATE_UPLOADED, STATE_NEEDS_REVIEW),
        (STATE_FINALIZED, STATE_CANCELLED),
        (STATE_FINALIZED, STATE_NEEDS_REVIEW),
        (STATE_CANCELLED, STATE_UPLOADED),
        (STATE_APPROVED_FOR_APPLY, STATE_CANCELLED),
        (STATE_CANCELLED_BY_APPROVER, STATE_NEEDS_REVIEW),
        (STATE_NEEDS_REVIEW, STATE_FINALIZED),
        ("not-a-state", STATE_UPLOADED),
    ],
)
def test_illegal_transitions(current: str, target: str) -> None:
    with pytest.raises(IllegalImportTransitionError) as raised:
        assert_transition(current, target)
    assert raised.value.details == {"current": current, "target": target}
    assert raised.value.error_code == "RECEIPT_IMPORT_ILLEGAL_TRANSITION"
