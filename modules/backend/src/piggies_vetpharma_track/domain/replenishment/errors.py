"""Replenishment domain errors (FR-7.1–FR-7.4)."""

from __future__ import annotations

from typing import Any


class ReplenishmentDomainError(Exception):
    """Base class for stock-policy / replenishment-request rule failures."""

    error_code: str = "REPLENISHMENT_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class StaleVersionError(ReplenishmentDomainError):
    """Optimistic-lock failure on approval/reject (maps to HTTP 409)."""

    error_code = "STALE_VERSION"

    def __init__(
        self,
        message: str = "Replenishment request version does not match",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ReplenishmentStateConflictError(ReplenishmentDomainError):
    """Illegal status transition (maps to HTTP 409)."""

    error_code = "REPLENISHMENT_STATE_CONFLICT"

    def __init__(
        self,
        message: str = "Replenishment request status transition is not allowed",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DispatchNotApprovedError(ReplenishmentDomainError):
    """Dispatch refused when the request is not approved (maps to HTTP 403)."""

    error_code = "DISPATCH_NOT_APPROVED"

    def __init__(
        self,
        message: str = "Replenishment request must be approved before dispatch",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ReplenishmentNotFoundError(ReplenishmentDomainError):
    """Policy or request does not exist in the tenant."""

    error_code = "REPLENISHMENT_NOT_FOUND"

    def __init__(
        self,
        message: str = "Replenishment resource not found",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidStockPolicyInputError(ReplenishmentDomainError):
    """Stock-policy inputs fail validation (maps to HTTP 422)."""

    error_code = "INVALID_STOCK_POLICY_INPUT"

    def __init__(
        self,
        message: str = "Stock policy inputs are invalid",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
