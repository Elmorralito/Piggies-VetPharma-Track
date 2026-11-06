"""Purchase-request domain errors."""

from __future__ import annotations

from typing import Any


class PurchaseRequestDomainError(Exception):
    """Base class for purchase-request rule failures."""

    error_code: str = "PURCHASE_REQUEST_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class StaleVersionError(PurchaseRequestDomainError):
    """Optimistic-lock failure on approve/reject/cancel/convert (HTTP 409)."""

    error_code = "STALE_VERSION"

    def __init__(
        self,
        message: str = "Purchase request version does not match",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseRequestStateConflictError(PurchaseRequestDomainError):
    """Illegal status transition (HTTP 409)."""

    error_code = "PURCHASE_REQUEST_STATE_CONFLICT"

    def __init__(
        self,
        message: str = "Purchase request status transition is not allowed",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseRequestNotFoundError(PurchaseRequestDomainError):
    """Request does not exist in the tenant."""

    error_code = "PURCHASE_REQUEST_NOT_FOUND"

    def __init__(
        self,
        message: str = "Purchase request not found",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseRequestNotApprovedError(PurchaseRequestDomainError):
    """Convert refused when the request is not approved (HTTP 403)."""

    error_code = "PURCHASE_REQUEST_NOT_APPROVED"

    def __init__(
        self,
        message: str = "Purchase request must be approved before creating a purchase order",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseRequestLineInvalidError(PurchaseRequestDomainError):
    """Create/convert refused when a line product, UoM, or resolved item is invalid."""

    error_code = "PURCHASE_REQUEST_LINE_INVALID"

    def __init__(
        self,
        message: str = "Purchase request line is invalid",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseRequestSelfApprovalError(PurchaseRequestDomainError):
    """Approver cannot decide their own request (separation of duties)."""

    error_code = "PURCHASE_REQUEST_SELF_APPROVAL"

    def __init__(
        self,
        message: str = "You cannot approve or reject your own purchase request",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
