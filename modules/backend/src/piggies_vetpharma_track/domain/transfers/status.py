"""Transfer status vocabulary and pure transition rules (FR-5.1 / FR-5.3)."""

from __future__ import annotations

from piggies_vetpharma_track.domain.transfers.errors import TransferStateConflictError

STATUS_INITIATED = "initiated"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"

TRANSFER_STATUSES = frozenset({STATUS_INITIATED, STATUS_COMPLETED, STATUS_CANCELLED})


def assert_can_complete(*, current_status: str) -> None:
    """Allow complete from initiated; replay completed; reject cancelled."""
    if current_status == STATUS_INITIATED:
        return
    if current_status == STATUS_COMPLETED:
        return  # idempotent replay handled by caller
    raise TransferStateConflictError(
        message="Only initiated transfers can be completed",
        details={"current_status": current_status, "requested": STATUS_COMPLETED},
    )


def assert_can_cancel(*, current_status: str) -> None:
    """Allow cancel from initiated; replay cancelled; reject completed."""
    if current_status == STATUS_INITIATED:
        return
    if current_status == STATUS_CANCELLED:
        return  # idempotent replay handled by caller
    raise TransferStateConflictError(
        message="Only initiated transfers can be cancelled",
        details={"current_status": current_status, "requested": STATUS_CANCELLED},
    )


def assert_can_update(*, current_status: str) -> None:
    """Allow header edits only while the transfer is still initiated."""
    if current_status == STATUS_INITIATED:
        return
    raise TransferStateConflictError(
        message="Only initiated transfers can be updated",
        details={"current_status": current_status},
    )


def next_status_on_complete(*, current_status: str) -> str:
    """Return completed, or raise when the transition is illegal."""
    assert_can_complete(current_status=current_status)
    return STATUS_COMPLETED


def next_status_on_cancel(*, current_status: str) -> str:
    """Return cancelled, or raise when the transition is illegal."""
    assert_can_cancel(current_status=current_status)
    return STATUS_CANCELLED
