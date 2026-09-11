"""Ledger domain errors."""

from __future__ import annotations

from typing import Any


class LedgerDomainError(Exception):
    """Base class for ledger rule failures."""

    error_code: str = "LEDGER_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class LinkedCorrectionRequiredError(LedgerDomainError):
    """Corrections must reference the transaction they offset."""

    error_code = "LINKED_CORRECTION_REQUIRED"

    def __init__(
        self,
        message: str = "Correction entries require corrects_transaction_id",
    ) -> None:
        super().__init__(message)


class CorrectionQuantityMismatchError(LedgerDomainError):
    """A linked correction must fully negate the original signed quantity."""

    error_code = "CORRECTION_QUANTITY_MISMATCH"

    def __init__(
        self,
        message: str = "Correction quantity must equal the negation of the original",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
