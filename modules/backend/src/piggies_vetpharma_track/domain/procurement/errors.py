"""Procurement receiving domain errors (FR-3.2)."""

from __future__ import annotations

from typing import Any


class ProcurementDomainError(Exception):
    """Base class for purchase-order receiving rule failures."""

    error_code: str = "PROCUREMENT_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class PurchaseOrderLineNotFoundError(ProcurementDomainError):
    error_code = "PO_LINE_NOT_FOUND"

    def __init__(self, message: str = "Purchase-order line not found in tenant") -> None:
        super().__init__(message)


class PurchaseOrderNotConfirmedError(ProcurementDomainError):
    error_code = "PO_NOT_CONFIRMED"

    def __init__(self, message: str = "Purchase order must be confirmed before receiving") -> None:
        super().__init__(message)


class PurchaseOrderLineCancelledError(ProcurementDomainError):
    error_code = "PO_LINE_CANCELLED"

    def __init__(self, message: str = "Cancelled purchase-order lines cannot be received") -> None:
        super().__init__(message)


class ReceiveBinOutsideDestinationSiteError(ProcurementDomainError):
    error_code = "RECEIVE_BIN_OUTSIDE_DESTINATION_SITE"

    def __init__(
        self,
        message: str = "Receive bin must belong to the purchase order destination site",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ActualCostRequiredError(ProcurementDomainError):
    error_code = "ACTUAL_RECEIPT_COST_REQUIRED"

    def __init__(
        self,
        message: str = "Actual unit_cost and currency must be provided at receipt time",
    ) -> None:
        super().__init__(message)
