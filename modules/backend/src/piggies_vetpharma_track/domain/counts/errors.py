"""Physical-count domain errors (FR-6.1 / FR-6.2 / FR-6.3 / FR-6.4)."""

from __future__ import annotations

from typing import Any


class CountDomainError(Exception):
    """Base class for inventory-count rule failures."""

    error_code: str = "COUNT_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class CountStateConflictError(CountDomainError):
    """Illegal status transition or edit after close (maps to HTTP 409)."""

    error_code = "COUNT_STATE_CONFLICT"

    def __init__(
        self,
        message: str = "Inventory count status transition is not allowed",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class CountNotFoundError(CountDomainError):
    """Count or count line does not exist in the tenant."""

    error_code = "COUNT_NOT_FOUND"

    def __init__(
        self,
        message: str = "Inventory count not found",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ZeroVarianceAdjustmentError(CountDomainError):
    """Adjustment refused when counted equals expected (maps to HTTP 422)."""

    error_code = "ZERO_VARIANCE_ADJUSTMENT"

    def __init__(
        self,
        message: str = "Cannot post an adjustment when variance is zero",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class CountAdjustmentAuditError(CountDomainError):
    """Missing required audit fields for a count-sourced adjustment."""

    error_code = "COUNT_ADJUSTMENT_AUDIT_REQUIRED"

    def __init__(
        self,
        message: str = "Count adjustments require reason, approver, and actor",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class CountLineAlreadyAdjustedError(CountDomainError):
    """A count line may produce at most one ledger adjustment."""

    error_code = "COUNT_LINE_ALREADY_ADJUSTED"

    def __init__(
        self,
        message: str = "Count line already has a posted adjustment",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class AdjustmentLotUnavailableError(CountDomainError):
    """Count adjustment cannot resolve a lot under FEFO lock for the variance."""

    error_code = "ADJUSTMENT_LOT_UNAVAILABLE"

    def __init__(
        self,
        message: str = "No suitable inventory lot for count adjustment",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class VarianceWithinToleranceError(CountDomainError):
    """Adjustment refused when |variance| is within the soft-drift tolerance."""

    error_code = "VARIANCE_WITHIN_TOLERANCE"

    def __init__(
        self,
        message: str = "Variance is within tolerance; no ledger adjustment is posted",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class CountDistinctApproverRequiredError(CountDomainError):
    """Large variances require an approver distinct from the counting actor."""

    error_code = "COUNT_DISTINCT_APPROVER_REQUIRED"

    def __init__(
        self,
        message: str = "Variance exceeds threshold; a distinct site approver is required",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
