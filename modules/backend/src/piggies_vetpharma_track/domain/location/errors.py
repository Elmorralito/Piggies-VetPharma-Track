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
