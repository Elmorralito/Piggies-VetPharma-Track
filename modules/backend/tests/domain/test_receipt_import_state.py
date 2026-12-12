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
    (STATE_CANCELLED_BY_APPROVER, STATE_CANCELLED),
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


def test_open_order_states_and_repository_cancel_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repository guards allow site/supplier edits in approved_for_apply and safe cancel when PO is cancelled."""
    from datetime import UTC, datetime
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from uuid import uuid4

    from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
    from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_import import (
        _OPEN_ORDER_STATES,
        SqlAlchemyReceiptImportRepository,
    )

    assert STATE_APPROVED_FOR_APPLY in _OPEN_ORDER_STATES

    # note_linked_order_cancelled returns cleanly for non-open states (e.g. failed duplicate upload)
    session = MagicMock()
    session.scalar.return_value = SimpleNamespace(state=STATE_FAILED)
    repo = SqlAlchemyReceiptImportRepository(session)
    monkeypatch.setattr(repo, "find_import_id_by_document_sha256", lambda **_kw: uuid4())
    repo.note_linked_order_cancelled(tenant_id=uuid4(), sha256="a" * 64)

    # _release_unconfirmed_order allows cancel when PO is already cancelled, but blocks when confirmed
    cancelled_po = SimpleNamespace(id=uuid4(), confirmed_at=None, cancelled_at=datetime.now(UTC))
    monkeypatch.setattr(repo, "_order_for_sha", lambda _t, _s: cancelled_po)
    repo._release_unconfirmed_order(uuid4(), "a" * 64, state=STATE_CANCELLED_BY_APPROVER)

    confirmed_po = SimpleNamespace(id=uuid4(), confirmed_at=datetime.now(UTC), cancelled_at=None)
    monkeypatch.setattr(repo, "_order_for_sha", lambda _t, _s: confirmed_po)
    with pytest.raises(ReceiptImportStateConflictError):
        repo._release_unconfirmed_order(uuid4(), "a" * 64, state=STATE_APPROVED_FOR_APPLY)
