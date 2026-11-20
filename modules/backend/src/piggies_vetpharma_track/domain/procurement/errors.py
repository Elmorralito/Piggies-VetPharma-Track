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
    """class PurchaseOrderLineNotFoundError."""

    error_code = "PO_LINE_NOT_FOUND"

    def __init__(self, message: str = "Purchase-order line not found in tenant") -> None:
        super().__init__(message)


class PurchaseOrderNotConfirmedError(ProcurementDomainError):
    """class PurchaseOrderNotConfirmedError."""

    error_code = "PO_NOT_CONFIRMED"

    def __init__(self, message: str = "Purchase order must be confirmed before receiving") -> None:
        super().__init__(message)


class PurchaseOrderLineCancelledError(ProcurementDomainError):
    """class PurchaseOrderLineCancelledError."""

    error_code = "PO_LINE_CANCELLED"

    def __init__(self, message: str = "Cancelled purchase-order lines cannot be received") -> None:
        super().__init__(message)


class ReceiveBinOutsideDestinationSiteError(ProcurementDomainError):
    """class ReceiveBinOutsideDestinationSiteError."""

    error_code = "RECEIVE_BIN_OUTSIDE_DESTINATION_SITE"

    def __init__(
        self,
        message: str = "Receive bin must belong to the purchase order destination site",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ActualCostRequiredError(ProcurementDomainError):
    """class ActualCostRequiredError."""

    error_code = "ACTUAL_RECEIPT_COST_REQUIRED"

    def __init__(
        self,
        message: str = "Actual unit_cost and currency must be provided at receipt time",
    ) -> None:
        super().__init__(message)


class SupplierNotFoundError(ProcurementDomainError):
    """class SupplierNotFoundError."""

    error_code = "SUPPLIER_NOT_FOUND"

    def __init__(self, message: str = "Supplier not found in tenant") -> None:
        super().__init__(message)


class SupplierInUseError(ProcurementDomainError):
    """Hard-delete refused because dependents still reference the supplier."""

    error_code = "SUPPLIER_IN_USE"

    def __init__(
        self,
        message: str = "Cannot delete: other records still use this supplier",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseOrderNotFoundError(ProcurementDomainError):
    """class PurchaseOrderNotFoundError."""

    error_code = "PURCHASE_ORDER_NOT_FOUND"

    def __init__(self, message: str = "Purchase order not found in tenant") -> None:
        super().__init__(message)


class PurchaseOrderAlreadyConfirmedError(ProcurementDomainError):
    """class PurchaseOrderAlreadyConfirmedError."""

    error_code = "PO_ALREADY_CONFIRMED"

    def __init__(self, message: str = "Purchase order is already confirmed") -> None:
        super().__init__(message)


class PurchaseOrderMetadataReasonRequiredError(ProcurementDomainError):
    """Audited PO metadata corrections require an operator reason."""

    error_code = "PO_METADATA_REASON_REQUIRED"

    def __init__(self, message: str = "A correction reason of at least three characters is required") -> None:
        super().__init__(message)


class PurchaseOrderSupplierChangeBlockedError(ProcurementDomainError):
    """Supplier cannot change after any line has received quantity."""

    error_code = "PO_SUPPLIER_CHANGE_BLOCKED"

    def __init__(
        self,
        message: str = "Supplier cannot change after stock has been received on this order",
    ) -> None:
        super().__init__(message)


class PurchaseOrderMetadataNoopError(ProcurementDomainError):
    """Correction request did not change any allowed fields."""

    error_code = "PO_METADATA_NOOP"

    def __init__(self, message: str = "No purchase order fields were changed") -> None:
        super().__init__(message)


class PurchaseOrderLineQtyBelowReceivedError(ProcurementDomainError):
    """Ordered quantity cannot fall below what was already received."""

    error_code = "PO_LINE_QTY_BELOW_RECEIVED"

    def __init__(
        self,
        message: str = "Ordered quantity cannot be less than quantity already received",
    ) -> None:
        super().__init__(message)


class PurchaseOrderLinePricingLockedError(ProcurementDomainError):
    """Line price/UOM cannot change after receipts exist."""

    error_code = "PO_LINE_PRICING_LOCKED"

    def __init__(
        self,
        message: str = "Unit cost, currency, and UOM cannot change after receipts were posted",
    ) -> None:
        super().__init__(message)


class PurchaseOrderLineCancelBlockedError(ProcurementDomainError):
    """Line cannot be cancelled while receipts remain."""

    error_code = "PO_LINE_CANCEL_BLOCKED"

    def __init__(
        self,
        message: str = "Cancel the line only when nothing was received, or reverse receipts in the ledger first",
    ) -> None:
        super().__init__(message)


class PurchaseOrderLineItemLockedError(ProcurementDomainError):
    """Catalog item on a line cannot change after receipts exist."""

    error_code = "PO_LINE_ITEM_LOCKED"

    def __init__(
        self,
        message: str = "Substitute the catalog item only when nothing was received on this line",
    ) -> None:
        super().__init__(message)


class DuplicateSupplierCodeError(ProcurementDomainError):
    """class DuplicateSupplierCodeError."""

    error_code = "DUPLICATE_SUPPLIER_CODE"

    def __init__(
        self,
        message: str = "Supplier code already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicatePoNumberError(ProcurementDomainError):
    """class DuplicatePoNumberError."""

    error_code = "DUPLICATE_PO_NUMBER"

    def __init__(
        self,
        message: str = "Purchase order number already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseOrderCancelConflictError(ProcurementDomainError):
    """class PurchaseOrderCancelConflictError."""

    error_code = "PURCHASE_ORDER_CANCEL_CONFLICT"

    def __init__(
        self,
        message: str = "Purchase order with receipts cannot be cancelled",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseOrderAlreadyCancelledError(ProcurementDomainError):
    """class PurchaseOrderAlreadyCancelledError."""

    error_code = "PURCHASE_ORDER_ALREADY_CANCELLED"

    def __init__(
        self,
        message: str = "Purchase order is already cancelled",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PurchaseOrderNotCancelledError(ProcurementDomainError):
    """Restore requires a soft-deleted (cancelled) purchase order."""

    error_code = "PURCHASE_ORDER_NOT_CANCELLED"

    def __init__(
        self,
        message: str = "Purchase order is not cancelled",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidAttachmentError(ProcurementDomainError):
    """Uploaded receipt is empty, too large, or not an allowed file type."""

    error_code = "ATTACHMENT_INVALID"

    def __init__(
        self,
        message: str = "Attachment is not valid",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class AttachmentNotFoundError(ProcurementDomainError):
    """Attachment does not exist on this purchase order in the tenant."""

    error_code = "ATTACHMENT_NOT_FOUND"

    def __init__(self, message: str = "Attachment not found on purchase order") -> None:
        super().__init__(message)


class DuplicateSupplierIdentifierTypeError(ProcurementDomainError):
    """class DuplicateSupplierIdentifierTypeError."""

    error_code = "DUPLICATE_SUPPLIER_IDENTIFIER_TYPE"

    def __init__(
        self,
        message: str = "Identification type code already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class UnknownSupplierIdentifierTypeError(ProcurementDomainError):
    """class UnknownSupplierIdentifierTypeError."""

    error_code = "UNKNOWN_SUPPLIER_IDENTIFIER_TYPE"

    def __init__(self, message: str = "Identification type was not found") -> None:
        super().__init__(message)


class InactiveSupplierIdentifierTypeError(ProcurementDomainError):
    """class InactiveSupplierIdentifierTypeError."""

    error_code = "INACTIVE_SUPPLIER_IDENTIFIER_TYPE"

    def __init__(self, message: str = "Identification type is inactive") -> None:
        super().__init__(message)


class InvalidSupplierIdentificationNumberError(ProcurementDomainError):
    """The number does not match the identification type's data type."""

    error_code = "INVALID_SUPPLIER_IDENTIFICATION_NUMBER"

    def __init__(
        self,
        message: str = "Identification number does not match the selected type",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidSupplierIdentifierTypeError(ProcurementDomainError):
    """class InvalidSupplierIdentifierTypeError."""

    error_code = "INVALID_SUPPLIER_IDENTIFIER_TYPE"

    def __init__(self, message: str = "Identification type is not valid") -> None:
        super().__init__(message)


class InvalidSupplierContactError(ProcurementDomainError):
    """Supplier identification or a contact channel failed validation."""

    error_code = "INVALID_SUPPLIER_CONTACT"

    def __init__(
        self,
        message: str = "Supplier contact is not valid",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
