"""Feed-mill domain errors (FR-2.5 / FR-2.6)."""

from __future__ import annotations

from typing import Any


class FeedMillDomainError(Exception):
    """Base class for feed-mill rule failures."""

    error_code: str = "FEED_MILL_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class RationNotFoundError(FeedMillDomainError):
    """class RationNotFoundError."""

    error_code = "RATION_NOT_FOUND"

    def __init__(self, message: str = "Ration not found in tenant") -> None:
        super().__init__(message)


class FeedBatchNotFoundError(FeedMillDomainError):
    """class FeedBatchNotFoundError."""

    error_code = "FEED_BATCH_NOT_FOUND"

    def __init__(self, message: str = "Feed batch not found in tenant") -> None:
        super().__init__(message)


class InclusionTotalMismatchError(FeedMillDomainError):
    """class InclusionTotalMismatchError."""

    error_code = "INCLUSION_TOTAL_MISMATCH"

    def __init__(
        self,
        message: str = "Ration line inclusion percentages must sum to the approved total",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicateRationVersionError(FeedMillDomainError):
    """class DuplicateRationVersionError."""

    error_code = "DUPLICATE_RATION_VERSION"

    def __init__(
        self,
        message: str = "Ration name and version already exist in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class DuplicateFeedBatchLotCodeError(FeedMillDomainError):
    """class DuplicateFeedBatchLotCodeError."""

    error_code = "DUPLICATE_FEED_BATCH_LOT_CODE"

    def __init__(
        self,
        message: str = "Feed batch lot_code already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
