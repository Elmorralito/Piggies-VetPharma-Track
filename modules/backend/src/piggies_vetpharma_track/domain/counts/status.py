"""Inventory-count status vocabulary and pure transition rules (FR-6.3)."""

from __future__ import annotations

from piggies_vetpharma_track.domain.counts.errors import CountStateConflictError

STATUS_OPEN = "open"
STATUS_CLOSED = "closed"

COUNT_STATUSES = frozenset({STATUS_OPEN, STATUS_CLOSED})


def assert_can_edit_lines(*, current_status: str) -> None:
    """Line mutations are allowed only while the count is open."""
    if current_status == STATUS_OPEN:
        return
    raise CountStateConflictError(
        message="Closed inventory counts cannot be edited",
        details={"current_status": current_status},
    )


def assert_can_close(*, current_status: str) -> None:
    """Allow close from open; reject a second close."""
    if current_status == STATUS_OPEN:
        return
    raise CountStateConflictError(
        message="Inventory count is already closed",
        details={"current_status": current_status, "requested": STATUS_CLOSED},
    )


def next_status_on_close(*, current_status: str) -> str:
    """Return closed, or raise when the transition is illegal."""
    assert_can_close(current_status=current_status)
    return STATUS_CLOSED
