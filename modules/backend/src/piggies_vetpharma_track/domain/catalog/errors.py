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
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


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


class InvalidFeedAttributesError(CatalogDomainError):
    """Feed-specific attributes (bulk_density, sack_weight) are invalid or on the wrong class."""

    error_code = "INVALID_FEED_ATTRIBUTES"

    def __init__(
        self,
        message: str = "Feed attributes are only valid for feed_ingredient items and must be positive",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidStageApplicabilityError(CatalogDomainError):
    """Stage code is not an active production stage for this organization."""

    error_code = "INVALID_STAGE_APPLICABILITY"

    def __init__(
        self,
        message: str = "Choose an active production stage, or leave stage blank",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidProductTagsError(CatalogDomainError):
    """Tag list failed normalization or exceeded limits."""

    error_code = "INVALID_PRODUCT_TAGS"

    def __init__(
        self,
        message: str = "Product tags are invalid",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidProductionStageError(CatalogDomainError):
    """Admin stage code or name is not usable."""

    error_code = "INVALID_PRODUCTION_STAGE"

    def __init__(
        self,
        message: str = "Enter a code and a name for the production stage",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicateProductionStageError(CatalogDomainError):
    """Another stage in this organization already uses that code."""

    error_code = "DUPLICATE_PRODUCTION_STAGE"

    def __init__(
        self,
        message: str = "That production stage code already exists",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ProductionStageNotFoundError(CatalogDomainError):
    """No production stage matches that id in the tenant."""

    error_code = "PRODUCTION_STAGE_NOT_FOUND"

    def __init__(self, message: str = "Production stage not found") -> None:
        super().__init__(message)


class InvalidCatalogPriceError(CatalogDomainError):
    """unit_price and currency must be provided together with valid ISO currency."""

    error_code = "INVALID_CATALOG_PRICE"

    def __init__(
        self,
        message: str = "unit_price and currency must both be set (currency ISO-4217)",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidIvaPercentError(CatalogDomainError):
    """iva_percent must be a percentage between 0 and 100 (inclusive)."""

    error_code = "INVALID_IVA_PERCENT"

    def __init__(
        self,
        message: str = "iva_percent must be between 0 and 100",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class ReferenceProductNotFoundError(CatalogDomainError):
    """class ReferenceProductNotFoundError."""

    error_code = "REFERENCE_PRODUCT_NOT_FOUND"

    def __init__(self, message: str = "Reference product not found in tenant") -> None:
        super().__init__(message)


class DuplicateReferenceProductCodeError(CatalogDomainError):
    """class DuplicateReferenceProductCodeError."""

    error_code = "DUPLICATE_REFERENCE_PRODUCT_CODE"

    def __init__(
        self,
        message: str = "Reference product code already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicateReferenceProductNameError(CatalogDomainError):
    """Tenant-scoped case-insensitive name collision (including inactive)."""

    error_code = "DUPLICATE_REFERENCE_PRODUCT_NAME"

    def __init__(
        self,
        message: str = "Reference product name already exists in tenant",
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


class UomUnknownError(CatalogDomainError):
    """UoM code is not in the tenant unit catalog."""

    error_code = "UOM_UNKNOWN"

    def __init__(
        self,
        message: str = "Unit of measure is not defined for this tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class UomTypeMismatchError(CatalogDomainError):
    """Quantity UoM is not the same unit type as the item base UdM."""

    error_code = "UOM_TYPE_MISMATCH"

    def __init__(
        self,
        message: str = "Quantity UoM must match the item base UdM type",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class UomInactiveError(CatalogDomainError):
    """Referenced unit or type is inactive."""

    error_code = "UOM_INACTIVE"

    def __init__(
        self,
        message: str = "Unit of measure is inactive",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicateUomCodeError(CatalogDomainError):
    """Type or unit code already exists in the tenant."""

    error_code = "DUPLICATE_UOM_CODE"

    def __init__(
        self,
        message: str = "UoM code already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class UomTypeNotFoundError(CatalogDomainError):
    """Unit type id not found in tenant."""

    error_code = "UOM_TYPE_NOT_FOUND"

    def __init__(self, message: str = "UoM type not found in tenant") -> None:
        super().__init__(message)


class InvalidUomLabelError(CatalogDomainError):
    """UoM type/unit display name failed validation."""

    error_code = "INVALID_UOM_LABEL"

    def __init__(self, message: str = "UoM label is not valid") -> None:
        super().__init__(message)


class CatalogInUseError(CatalogDomainError):
    """Hard-delete refused because dependents still reference the row."""

    error_code = "CATALOG_IN_USE"

    def __init__(
        self,
        message: str = "Cannot delete: other records still use this catalog entry",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class CatalogRepointInvalidError(CatalogDomainError):
    """Replacement target is missing, self, or incompatible for reassignment."""

    error_code = "CATALOG_REPOINT_INVALID"

    def __init__(
        self,
        message: str = "Cannot repoint to that catalog entry",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
