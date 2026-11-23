"""Feed-mill domain errors (FR-2.5 / FR-2.6 / dual-measure storage)."""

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


class SackWeightMissingError(FeedMillDomainError):
    """Sack quantity supplied for a feed item that has no configured sack_weight."""

    error_code = "SACK_WEIGHT_MISSING"

    def __init__(
        self,
        message: str = "Configure sack_weight on this feed item before recording sack quantities",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class BulkDensityMissingError(FeedMillDomainError):
    """Volumetric quantity supplied for a feed product with no configured bulk_density."""

    error_code = "BULK_DENSITY_MISSING"

    def __init__(
        self,
        message: str = "Configure bulk_density on the reference product before using volumetric units",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class UomNotConvertibleError(FeedMillDomainError):
    """Entered UoM cannot be converted to the item's canonical base_uom."""

    error_code = "UOM_NOT_CONVERTIBLE"

    def __init__(
        self,
        message: str = "Unit of measure cannot be converted to the item base unit",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class FeedWeightUomInvalidError(FeedMillDomainError):
    """Tenant canonical feed_weight_uom must be an active mass unit."""

    error_code = "FEED_WEIGHT_UOM_INVALID"

    def __init__(
        self,
        message: str = "feed_weight_uom must be an active mass unit",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class BinEntryUomMismatchError(FeedMillDomainError):
    """Entered unit is not permitted for the target bin's storage kind / fixed unit."""

    error_code = "BIN_ENTRY_UOM_MISMATCH"

    def __init__(
        self,
        message: str = "Entered unit is not allowed for this storage bin or hopper",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
