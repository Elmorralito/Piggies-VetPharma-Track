"""Location hierarchy domain errors (FR-1.3)."""

from __future__ import annotations

from typing import Any


class LocationDomainError(Exception):
    """Base class for location hierarchy failures."""

    error_code: str = "LOCATION_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class LocationNotFoundError(LocationDomainError):
    """class LocationNotFoundError."""

    error_code = "LOCATION_NOT_FOUND"

    def __init__(
        self,
        message: str = "Location node not found in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


# Back-compat alias used by early drafts.
LocationNodeNotFoundError = LocationNotFoundError


class DuplicateLocationCodeError(LocationDomainError):
    """class DuplicateLocationCodeError."""

    error_code = "DUPLICATE_LOCATION_CODE"

    def __init__(
        self,
        message: str = "Location code already exists under parent",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class PenBinHierarchyDisabledError(LocationDomainError):
    """Manual pen/bin management is off until a tenant admin enables it."""

    error_code = "PEN_BIN_HIERARCHY_DISABLED"

    def __init__(
        self,
        message: str = (
            "Pen/bin hierarchy is disabled for this tenant. A tenant administrator can enable it in admin settings."
        ),
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidFeedStorageModeError(LocationDomainError):
    """feed_storage_mode must be sacks, hoppers, or both."""

    error_code = "INVALID_FEED_STORAGE_MODE"

    def __init__(
        self,
        message: str = "feed_storage_mode must be 'sacks', 'hoppers', or 'both'",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidBinStorageKindError(LocationDomainError):
    """storage_kind must be general, sack_storage, or hopper."""

    error_code = "INVALID_BIN_STORAGE_KIND"

    def __init__(
        self,
        message: str = "storage_kind must be 'general', 'sack_storage', or 'hopper'",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class StorageModeBinConflictError(LocationDomainError):
    """Requested bin kind or mode change conflicts with active locations."""

    error_code = "STORAGE_MODE_BIN_CONFLICT"

    def __init__(
        self,
        message: str = "Storage kind conflicts with site/barn feed storage mode",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class HopperCapacityRequiredError(LocationDomainError):
    """Hoppers must declare capacity_quantity > 0 and a mass or volume capacity_uom."""

    error_code = "HOPPER_CAPACITY_REQUIRED"

    def __init__(
        self,
        message: str = "Hopper bins require a positive capacity_quantity and a mass or volume capacity_uom",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class HopperUnitImmutableError(LocationDomainError):
    """Hopper capacity_uom / storage_kind cannot change once ledger movements exist."""

    error_code = "HOPPER_UNIT_IMMUTABLE"

    def __init__(
        self,
        message: str = "Hopper fixed unit cannot be changed after stock movements exist",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


# Default storage nodes auto-created under a barn when hierarchy is disabled.
DEFAULT_PEN_CODE = "_DEFAULT"
DEFAULT_BIN_CODE = "_DEFAULT"
