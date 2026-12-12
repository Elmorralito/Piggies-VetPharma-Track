"""Receipt-import domain errors. Evidence and workflow only — no stock facts."""

from __future__ import annotations

from typing import Any

from piggies_vetpharma_track.domain.identity.errors import AuthorizationError


class ReceiptIntelligenceError(Exception):
    """Base class for receipt-import rule failures."""

    error_code: str = "RECEIPT_INTELLIGENCE_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class IllegalImportTransitionError(ReceiptIntelligenceError):
    """The import state machine rejects this edge."""

    error_code = "RECEIPT_IMPORT_ILLEGAL_TRANSITION"

    def __init__(self, *, current: str, target: str) -> None:
        super().__init__(
            "Receipt import cannot move to that state",
            details={"current": current, "target": target},
        )


class InvalidReceiptPdfError(ReceiptIntelligenceError):
    """Uploaded bytes are not a readable PDF inside the size and page limits."""

    error_code = "RECEIPT_PDF_INVALID"

    def __init__(
        self,
        message: str = "Receipt document must be a readable PDF",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ReceiptImportNotFoundError(ReceiptIntelligenceError):
    """No receipt import with this id exists in the tenant."""

    error_code = "RECEIPT_IMPORT_NOT_FOUND"

    def __init__(self, message: str = "Receipt import not found") -> None:
        super().__init__(message)


class ReceiptAiAssistFeedbackNotFoundError(ReceiptIntelligenceError):
    """No detached (or matching) AI-assist feedback row for this tenant."""

    error_code = "RECEIPT_AI_ASSIST_FEEDBACK_NOT_FOUND"

    def __init__(self, message: str = "Receipt AI assist feedback not found") -> None:
        super().__init__(message)


class ReceiptDestinationMismatchError(ReceiptIntelligenceError):
    """Supplier, site, or barn is missing, inactive, or not in the selected site."""

    error_code = "RECEIPT_DESTINATION_MISMATCH"

    def __init__(
        self,
        message: str = "Supplier, site, and barn must be active and the barn must belong to the site",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicateReceiptDocumentError(ReceiptIntelligenceError):
    """The same PDF bytes were already stored for this tenant."""

    error_code = "DUPLICATE_RECEIPT_DOCUMENT"

    def __init__(
        self,
        message: str = "This PDF was already uploaded",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ReceiptSubmissionBlockedError(ReceiptIntelligenceError):
    """Ambiguous page or invoice boundaries cannot move to pending approval."""

    error_code = "RECEIPT_IMPORT_BLOCKED"

    def __init__(
        self,
        message: str = "Receipt import is blocked until page and invoice boundaries are clear",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ReceiptOrderUploaderError(AuthorizationError):
    """Only the user who stored the receipt may open its purchase order."""

    error_code = "RECEIPT_ORDER_UPLOADER_ONLY"

    def __init__(self) -> None:
        super().__init__("Only the user who stored this receipt can load the purchase order")


class ReceiptImportCancelForbiddenError(AuthorizationError):
    """Only the uploader or a tenant admin may cancel/delete an in-progress import."""

    error_code = "RECEIPT_IMPORT_CANCEL_FORBIDDEN"

    def __init__(self) -> None:
        super().__init__("Only the user who stored this receipt, or an organization admin, can delete it")


class ReceiptImportStateConflictError(ReceiptIntelligenceError):
    """The import is not in a state that accepts this command."""

    error_code = "RECEIPT_IMPORT_STATE_CONFLICT"

    def __init__(
        self,
        message: str = "Receipt import cannot accept a document in its current state",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ReceiptManualLineItemError(ReceiptIntelligenceError):
    """A manually added receipt line references an item outside the receipt's supplier catalog."""

    error_code = "RECEIPT_MANUAL_LINE_ITEM_INVALID"

    def __init__(self, item_id: str) -> None:
        super().__init__(
            "Manual receipt line item must belong to the receipt's active supplier catalog",
            details={"item_id": item_id},
        )
