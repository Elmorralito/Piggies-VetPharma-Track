"""Catalog domain errors (FR-2.x)."""

from __future__ import annotations

from typing import Any


class CatalogDomainError(Exception):
    """Base class for catalog rule failures."""

    error_code: str = "CATALOG_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class InventoryItemNotFoundError(CatalogDomainError):
    """class InventoryItemNotFoundError."""

    error_code = "INVENTORY_ITEM_NOT_FOUND"

    def __init__(self, message: str = "Inventory item not found in tenant") -> None:
        super().__init__(message)


class InvalidItemClassError(CatalogDomainError):
    """class InvalidItemClassError."""

    error_code = "INVALID_ITEM_CLASS"

    def __init__(
        self,
        message: str = "item_class is not a known catalog class",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class MedicalAttributesRequiredError(CatalogDomainError):
    """class MedicalAttributesRequiredError."""

    error_code = "MEDICAL_ATTRIBUTES_REQUIRED"

    def __init__(
        self,
        message: str = "medical_product items require medical subtype attributes",
    ) -> None:
        super().__init__(message)


class InvalidStorageConditionError(CatalogDomainError):
    """class InvalidStorageConditionError."""

    error_code = "INVALID_STORAGE_CONDITION"

    def __init__(
        self,
        message: str = "storage_condition is not an allowed value",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicateInventoryItemCodeError(CatalogDomainError):
    """class DuplicateInventoryItemCodeError."""

    error_code = "DUPLICATE_INVENTORY_ITEM_CODE"

    def __init__(
        self,
        message: str = "Inventory item code already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
