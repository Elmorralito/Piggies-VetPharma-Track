"""Purchase-request status vocabulary and transition rules.

Worker need-requests (no supplier/price) wait for approval before conversion
to a purchase order. Distinct from policy-driven replenishment_request.
"""

from __future__ import annotations

from piggies_vetpharma_track.domain.purchase_request.errors import (
    PurchaseRequestStateConflictError,
    StaleVersionError,
)

STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
STATUS_CANCELLED = "cancelled"
STATUS_CONVERTED = "converted"

REQUEST_STATUSES = frozenset(
    {
        STATUS_DRAFT,
        STATUS_APPROVED,
        STATUS_REJECTED,
        STATUS_CANCELLED,
        STATUS_CONVERTED,
    }
)


def _assert_expected_version(*, current_version: int, expected_version: int) -> None:
    if current_version != expected_version:
        raise StaleVersionError(
            details={
                "current_version": current_version,
                "expected_version": expected_version,
            }
        )


def assert_can_approve(*, current_status: str, current_version: int, expected_version: int) -> None:
    """function assert_can_approve."""
    _assert_expected_version(current_version=current_version, expected_version=expected_version)
    if current_status == STATUS_DRAFT:
        return
    raise PurchaseRequestStateConflictError(
        message="Only draft purchase requests can be approved",
        details={"current_status": current_status, "requested": STATUS_APPROVED},
    )


def assert_can_reject(*, current_status: str, current_version: int, expected_version: int) -> None:
    """function assert_can_reject."""
    _assert_expected_version(current_version=current_version, expected_version=expected_version)
    if current_status == STATUS_DRAFT:
        return
    raise PurchaseRequestStateConflictError(
        message="Only draft purchase requests can be rejected",
        details={"current_status": current_status, "requested": STATUS_REJECTED},
    )


def assert_can_cancel(*, current_status: str, current_version: int, expected_version: int) -> None:
    """function assert_can_cancel."""
    _assert_expected_version(current_version=current_version, expected_version=expected_version)
    if current_status in {STATUS_DRAFT, STATUS_APPROVED}:
        return
    raise PurchaseRequestStateConflictError(
        message="Only draft or approved purchase requests can be cancelled",
        details={"current_status": current_status, "requested": STATUS_CANCELLED},
    )


def assert_can_convert(*, current_status: str, current_version: int, expected_version: int) -> None:
    """function assert_can_convert."""
    _assert_expected_version(current_version=current_version, expected_version=expected_version)
    if current_status == STATUS_APPROVED:
        return
    raise PurchaseRequestStateConflictError(
        message="Only approved purchase requests can be converted to a purchase order",
        details={"current_status": current_status, "requested": STATUS_CONVERTED},
    )


def next_version_after_decision(*, current_version: int) -> int:
    """function next_version_after_decision."""
    return current_version + 1
