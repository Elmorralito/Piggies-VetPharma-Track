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


# Default storage nodes auto-created under a barn when hierarchy is disabled.
DEFAULT_PEN_CODE = "_DEFAULT"
DEFAULT_BIN_CODE = "_DEFAULT"
