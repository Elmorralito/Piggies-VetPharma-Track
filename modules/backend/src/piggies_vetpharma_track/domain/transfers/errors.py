"""Stock-transfer domain errors (FR-5.1 / FR-5.2 / FR-5.3)."""

from __future__ import annotations

from typing import Any


class TransferDomainError(Exception):
    """Base class for transfer rule failures."""

    error_code: str = "TRANSFER_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class TransferStateConflictError(TransferDomainError):
    """Illegal or concurrent status transition (maps to HTTP 409)."""

    error_code = "TRANSFER_STATE_CONFLICT"

    def __init__(
        self,
        message: str = "Transfer status transition is not allowed",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class TransferNotFoundError(TransferDomainError):
    """Transfer does not exist in the tenant."""

    error_code = "TRANSFER_NOT_FOUND"

    def __init__(
        self,
        message: str = "Stock transfer not found",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class SameBinTransferError(TransferDomainError):
    """Source and destination bins must differ."""

    error_code = "SAME_BIN_TRANSFER"

    def __init__(self, message: str = "Source and destination bins must differ") -> None:
        super().__init__(message)


class UnpairedTransferLegsError(TransferDomainError):
    """Completed transfer legs violate the exactly-two paired-leg invariant."""

    error_code = "UNPAIRED_TRANSFER_LEGS"

    def __init__(
        self,
        message: str = "Completed transfer requires exactly two equal opposite ledger legs",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class FullLotTransferRequiredError(TransferDomainError):
    """V1 transfers relocate an entire lot; quantity must equal source on-hand."""

    error_code = "FULL_LOT_TRANSFER_REQUIRED"

    def __init__(
        self,
        message: str = "Transfer quantity must equal the lot on-hand at the source bin",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PartialTransferNotAllowedError(TransferDomainError):
    """Partial lot-split transfers apply only to feed items in 'both' storage mode."""

    error_code = "PARTIAL_TRANSFER_NOT_ALLOWED"

    def __init__(
        self,
        message: str = "Partial lot-split transfers require a feed item and 'both' storage mode",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
