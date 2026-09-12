"""Replenishment-request status vocabulary and transition rules (FR-7.2 / FR-7.3)."""

from __future__ import annotations

from piggies_vetpharma_track.domain.replenishment.errors import (
    DispatchNotApprovedError,
    ReplenishmentStateConflictError,
    StaleVersionError,
)

STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
STATUS_DISPATCHED = "dispatched"

REQUEST_STATUSES = frozenset(
    {STATUS_DRAFT, STATUS_APPROVED, STATUS_REJECTED, STATUS_DISPATCHED},
)


def assert_can_approve(*, current_status: str, current_version: int, expected_version: int) -> None:
    """Allow approve only from draft when the caller holds the current version.

    Version is checked first so concurrent losers surface as ``STALE_VERSION``
    (FR-7.2 / NFR-1.3) rather than a generic state conflict after the winner
    already transitioned the row out of draft.
    """
    _assert_expected_version(current_version=current_version, expected_version=expected_version)
    if current_status == STATUS_DRAFT:
        return
    raise ReplenishmentStateConflictError(
        message="Only draft replenishment requests can be approved",
        details={"current_status": current_status, "requested": STATUS_APPROVED},
    )


def assert_can_reject(*, current_status: str, current_version: int, expected_version: int) -> None:
    """Allow reject only from draft when the caller holds the current version."""
    _assert_expected_version(current_version=current_version, expected_version=expected_version)
    if current_status == STATUS_DRAFT:
        return
    raise ReplenishmentStateConflictError(
        message="Only draft replenishment requests can be rejected",
        details={"current_status": current_status, "requested": STATUS_REJECTED},
    )


def assert_can_dispatch(*, current_status: str) -> None:
    """Dispatch requires an approved decision; otherwise raise 403-mapped error."""
    if current_status == STATUS_APPROVED:
        return
    raise DispatchNotApprovedError(
        message="Replenishment request must be approved before dispatch",
        details={"current_status": current_status, "requested": STATUS_DISPATCHED},
    )


def next_status_on_approve(*, current_status: str, current_version: int, expected_version: int) -> str:
    """Return approved after validating version and draft status."""
    assert_can_approve(
        current_status=current_status,
        current_version=current_version,
        expected_version=expected_version,
    )
    return STATUS_APPROVED


def next_status_on_reject(*, current_status: str, current_version: int, expected_version: int) -> str:
    """Return rejected after validating version and draft status."""
    assert_can_reject(
        current_status=current_status,
        current_version=current_version,
        expected_version=expected_version,
    )
    return STATUS_REJECTED


def next_status_on_dispatch(*, current_status: str) -> str:
    """Return dispatched after validating approval."""
    assert_can_dispatch(current_status=current_status)
    return STATUS_DISPATCHED


def next_version_after_decision(*, current_version: int) -> int:
    """Bump optimistic-lock version after a successful decision write."""
    return current_version + 1


def _assert_expected_version(*, current_version: int, expected_version: int) -> None:
    """Raise ``STALE_VERSION`` when the caller's expected version is outdated."""
    if current_version == expected_version:
        return
    raise StaleVersionError(
        details={
            "current_version": current_version,
            "expected_version": expected_version,
        },
    )
