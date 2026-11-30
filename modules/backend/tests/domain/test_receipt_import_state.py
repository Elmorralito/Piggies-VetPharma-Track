"""Receipt-import state machine (sampled edges, not the full adjacency table)."""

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

# One representative legal exit per live state (+ cancel-from-extracting for delete UX).
_LEGAL_SAMPLE: tuple[tuple[str, str], ...] = (
    (STATE_UPLOADED, STATE_EXTRACTING),
    (STATE_EXTRACTING, STATE_NEEDS_REVIEW),
    (STATE_EXTRACTING, STATE_CANCELLED),
    (STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL),
    (STATE_PENDING_APPROVAL, STATE_APPROVED_FOR_APPLY),
    (STATE_APPROVED_FOR_APPLY, STATE_FINALIZED),
    (STATE_FAILED, STATE_CANCELLED),
    (STATE_CANCELLED_BY_APPROVER, STATE_EXTRACTING),
)

_ILLEGAL_SAMPLE: tuple[tuple[str, str], ...] = (
    (STATE_UPLOADED, STATE_FINALIZED),
    (STATE_FINALIZED, STATE_CANCELLED),
    (STATE_CANCELLED, STATE_UPLOADED),
    (STATE_APPROVED_FOR_APPLY, STATE_CANCELLED),
    ("not-a-state", STATE_UPLOADED),
)


@pytest.mark.parametrize(("current", "target"), _LEGAL_SAMPLE)
def test_legal_transitions(current: str, target: str) -> None:
    assert_transition(current, target)


@pytest.mark.parametrize(("current", "target"), _ILLEGAL_SAMPLE)
def test_illegal_transitions(current: str, target: str) -> None:
    with pytest.raises(IllegalImportTransitionError) as raised:
        assert_transition(current, target)
    assert raised.value.details == {"current": current, "target": target}
    assert raised.value.error_code == "RECEIPT_IMPORT_ILLEGAL_TRANSITION"


def test_terminal_states_have_no_exit() -> None:
    for state in (STATE_FINALIZED, STATE_CANCELLED):
        with pytest.raises(IllegalImportTransitionError):
            assert_transition(state, STATE_NEEDS_REVIEW)
