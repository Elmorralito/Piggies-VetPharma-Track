"""Per-site and per-barn feed storage modes and bin-kind validation."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from piggies_vetpharma_track.domain.location.errors import (
    HopperCapacityRequiredError,
    InvalidBinStorageKindError,
    InvalidFeedStorageModeError,
    StorageModeBinConflictError,
)

STORAGE_MODE_SACKS = "sacks"
STORAGE_MODE_HOPPERS = "hoppers"
STORAGE_MODE_BOTH = "both"

FEED_STORAGE_MODES: frozenset[str] = frozenset(
    {
        STORAGE_MODE_SACKS,
        STORAGE_MODE_HOPPERS,
        STORAGE_MODE_BOTH,
    }
)

BIN_STORAGE_GENERAL = "general"
BIN_STORAGE_SACK_STORAGE = "sack_storage"
BIN_STORAGE_HOPPER = "hopper"

BIN_STORAGE_KINDS: frozenset[str] = frozenset(
    {
        BIN_STORAGE_GENERAL,
        BIN_STORAGE_SACK_STORAGE,
        BIN_STORAGE_HOPPER,
    }
)

HOPPER_ALLOWED_UOM_TYPES: frozenset[str] = frozenset({"mass", "volume"})


def normalize_feed_storage_mode(
    mode: str | None,
    *,
    allow_none: bool = False,
) -> str | None:
    """Validate and normalize a feed storage mode string."""
    if mode is None:
        if allow_none:
            return None
        raise InvalidFeedStorageModeError(details={"feed_storage_mode": None})
    cleaned = mode.strip().lower()
    if cleaned not in FEED_STORAGE_MODES:
        raise InvalidFeedStorageModeError(details={"feed_storage_mode": mode})
    return cleaned


def normalize_bin_storage_kind(kind: str | None) -> str:
    """Validate and normalize ``bin.storage_kind`` (defaults to ``general``)."""
    if kind is None:
        return BIN_STORAGE_GENERAL
    cleaned = kind.strip().lower()
    if cleaned not in BIN_STORAGE_KINDS:
        raise InvalidBinStorageKindError(details={"storage_kind": kind})
    return cleaned


def resolve_effective_storage_mode(
    *,
    site_mode: str,
    barn_mode: str | None,
) -> tuple[str, bool]:
    """Return ``(effective_mode, inherited)`` for a barn under a site."""
    normalized_site = normalize_feed_storage_mode(site_mode, allow_none=False)
    assert normalized_site is not None
    if barn_mode is None:
        return normalized_site, True
    normalized_barn = normalize_feed_storage_mode(barn_mode, allow_none=False)
    assert normalized_barn is not None
    return normalized_barn, False


def is_bin_kind_allowed_for_mode(*, storage_kind: str, effective_mode: str) -> bool:
    """True when ``storage_kind`` is permitted under ``effective_mode``."""
    kind = normalize_bin_storage_kind(storage_kind)
    mode = normalize_feed_storage_mode(effective_mode, allow_none=False)
    if kind == BIN_STORAGE_GENERAL:
        return True
    if kind == BIN_STORAGE_SACK_STORAGE:
        return mode in {STORAGE_MODE_SACKS, STORAGE_MODE_BOTH}
    return mode in {STORAGE_MODE_HOPPERS, STORAGE_MODE_BOTH}


def assert_bin_kind_allowed_for_mode(*, storage_kind: str, effective_mode: str) -> None:
    """Fail closed when creating or updating a bin disallowed by the barn/site mode."""
    if not is_bin_kind_allowed_for_mode(storage_kind=storage_kind, effective_mode=effective_mode):
        raise StorageModeBinConflictError(
            message=(f"Storage kind '{storage_kind}' is not allowed under feed storage mode '{effective_mode}'"),
            details={"storage_kind": storage_kind, "effective_feed_storage_mode": effective_mode},
        )


def assert_mode_allows_active_bin_kinds(
    *,
    effective_mode: str,
    active_bin_kinds: Iterable[str],
) -> None:
    """Block mode transitions while incompatible child bins remain active."""
    for kind in active_bin_kinds:
        if not is_bin_kind_allowed_for_mode(storage_kind=kind, effective_mode=effective_mode):
            raise StorageModeBinConflictError(
                message=(
                    f"Cannot switch feed storage mode to '{effective_mode}' while active "
                    f"'{kind}' bins exist; deactivate them first"
                ),
                details={"storage_kind": kind, "effective_feed_storage_mode": effective_mode},
            )


def assert_hopper_capacity_valid(
    *,
    storage_kind: str,
    capacity_quantity: Decimal | None,
    capacity_uom: str | None,
    capacity_uom_type_code: str | None,
) -> None:
    """Hoppers must specify a positive capacity in a mass or volume unit."""
    if normalize_bin_storage_kind(storage_kind) != BIN_STORAGE_HOPPER:
        return
    if capacity_quantity is None or capacity_quantity <= 0 or not (capacity_uom or "").strip():
        raise HopperCapacityRequiredError(
            details={
                "capacity_quantity": str(capacity_quantity) if capacity_quantity is not None else None,
                "capacity_uom": capacity_uom,
            },
        )
    if capacity_uom_type_code not in HOPPER_ALLOWED_UOM_TYPES:
        raise HopperCapacityRequiredError(
            message="Hopper capacity_uom must be a mass or volume unit",
            details={
                "capacity_uom": capacity_uom,
                "uom_type": capacity_uom_type_code,
            },
        )
