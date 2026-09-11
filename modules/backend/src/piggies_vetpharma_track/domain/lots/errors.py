"""Lots domain errors."""

from __future__ import annotations

from typing import Any


class LotDomainError(Exception):
    """Base class for lot receiving / allocation rule failures."""

    error_code: str = "LOT_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class MedicalLotExpiryRequiredError(LotDomainError):
    """Medical lots must include an expiry date at receipt."""

    error_code = "MEDICAL_LOT_EXPIRY_REQUIRED"

    def __init__(self, message: str = "Medical lots require expiry_date at receipt") -> None:
        super().__init__(message)


class InsufficientStockError(LotDomainError):
    """FEFO allocation cannot cover the requested quantity."""

    error_code = "INSUFFICIENT_STOCK"

    def __init__(
        self,
        message: str = "Insufficient stock for FEFO allocation",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
