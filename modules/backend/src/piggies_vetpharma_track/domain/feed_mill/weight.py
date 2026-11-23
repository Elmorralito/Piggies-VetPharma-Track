"""Standardized weight conversion for sacks, mass, and volumetric hoppers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from piggies_vetpharma_track.domain.feed_mill.errors import (
    BinEntryUomMismatchError,
    BulkDensityMissingError,
    SackWeightMissingError,
    UomNotConvertibleError,
)
from piggies_vetpharma_track.domain.feed_mill.storage_mode import (
    BIN_STORAGE_GENERAL,
    BIN_STORAGE_HOPPER,
    BIN_STORAGE_SACK_STORAGE,
    normalize_bin_storage_kind,
)

SACK_UOM_CODE = "sack"
_SCALE = Decimal("0.000001")
_ZERO = Decimal("0")

# Exact conversion factors to canonical kg (mass) and L (volume).
MASS_TO_KG: Mapping[str, Decimal] = {
    "kg": Decimal("1"),
    "g": Decimal("0.001"),
    "mg": Decimal("0.000001"),
    "ton": Decimal("1000"),
    "lb": Decimal("0.45359237"),
}

VOLUME_TO_L: Mapping[str, Decimal] = {
    "L": Decimal("1"),
    "ml": Decimal("0.001"),
    "m3": Decimal("1000"),
}


def quantize_weight(value: Decimal) -> Decimal:
    """Round once to 6 decimals using half-even (Numeric(18, 6))."""
    return value.quantize(_SCALE, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True, slots=True)
class FeedWeightProfile:
    """Conversion attributes anchored to the product reference and feed item."""

    base_uom: str
    sack_weight: Decimal | None = None  # in base_uom
    bulk_density: Decimal | None = None  # kg / L


@dataclass(frozen=True, slots=True)
class ResolvedWeight:
    """Result of normalizing an entered quantity + UoM into item ``base_uom``."""

    base_quantity: Decimal
    base_uom: str
    entered_quantity: Decimal
    entered_uom: str
    conversion_factor: Decimal


def to_base_weight(
    *,
    quantity: Decimal,
    entered_uom: str,
    profile: FeedWeightProfile,
    conversions: Mapping[tuple[str, str], Decimal] | None = None,
) -> ResolvedWeight:
    """Convert sack, mass, or volumetric quantity into the item's canonical ``base_uom``."""
    src = entered_uom.strip()
    dst = profile.base_uom.strip()
    if not src or not dst:
        raise UomNotConvertibleError(details={"entered_uom": entered_uom, "base_uom": profile.base_uom})

    if src == dst:
        factor = Decimal("1")
    elif src == SACK_UOM_CODE:
        if profile.sack_weight is None or profile.sack_weight <= _ZERO:
            raise SackWeightMissingError(details={"entered_uom": src, "base_uom": dst})
        factor = profile.sack_weight
    elif conversions is not None and (src, dst) in conversions:
        factor = conversions[(src, dst)]
    elif src in MASS_TO_KG and dst in MASS_TO_KG:
        factor = MASS_TO_KG[src] / MASS_TO_KG[dst]
    elif src in VOLUME_TO_L and dst in MASS_TO_KG:
        if profile.bulk_density is None or profile.bulk_density <= _ZERO:
            raise BulkDensityMissingError(details={"entered_uom": src, "base_uom": dst})
        kg_per_entered = VOLUME_TO_L[src] * profile.bulk_density
        factor = kg_per_entered / MASS_TO_KG[dst]
    else:
        raise UomNotConvertibleError(details={"entered_uom": src, "base_uom": dst})

    if factor <= _ZERO:
        raise UomNotConvertibleError(details={"entered_uom": src, "base_uom": dst, "factor": str(factor)})

    return ResolvedWeight(
        base_quantity=quantize_weight(quantity * factor),
        base_uom=dst,
        entered_quantity=quantize_weight(quantity),
        entered_uom=src,
        conversion_factor=quantize_weight(factor),
    )


def convert_mass(*, quantity: Decimal, from_uom: str, to_uom: str) -> Decimal:
    """Convert a mass quantity between two known mass units (e.g. item base_uom → tenant feed_weight_uom)."""
    src = from_uom.strip()
    dst = to_uom.strip()
    if src == dst:
        return quantize_weight(quantity)
    if src not in MASS_TO_KG or dst not in MASS_TO_KG:
        raise UomNotConvertibleError(details={"from_uom": src, "to_uom": dst})
    factor = MASS_TO_KG[src] / MASS_TO_KG[dst]
    return quantize_weight(quantity * factor)


def to_litres(*, weight: Decimal, base_uom: str, bulk_density: Decimal) -> Decimal:
    """Convert a ledger weight in ``base_uom`` into litres using ``bulk_density`` (kg/L)."""
    if bulk_density <= _ZERO:
        raise BulkDensityMissingError(details={"base_uom": base_uom})
    kg = convert_mass(quantity=weight, from_uom=base_uom, to_uom="kg")
    return quantize_weight(kg / bulk_density)


def to_sacks_and_remainder(*, weight: Decimal, sack_weight: Decimal) -> tuple[int, Decimal]:
    """Derive ``(whole_sacks, open_remainder_weight)`` from a ledger weight."""
    if sack_weight <= _ZERO:
        raise SackWeightMissingError()
    if weight <= _ZERO:
        return 0, quantize_weight(_ZERO)
    whole = int(weight // sack_weight)
    remainder = quantize_weight(weight - (Decimal(whole) * sack_weight))
    return whole, remainder


def validate_bin_entry_uom(
    *,
    storage_kind: str,
    capacity_uom: str | None,
    capacity_uom_type_code: str | None,
    entered_uom: str,
    entered_uom_type_code: str | None,
    operation: str,
) -> None:
    """Enforce the entry-unit matrix for sack storage vs. fixed-unit hoppers.

    - ``general``: any convertible unit is allowed.
    - ``sack_storage``: accepts ``sack`` or any ``mass`` unit.
    - ``hopper``:
      - ``consume`` / ``count``: must use the hopper's exact fixed ``capacity_uom``.
      - ``receive`` / ``transfer_in``: weight hoppers accept ``sack`` or any ``mass`` unit;
        volume hoppers accept ``sack``, any ``mass`` unit, or any ``volume`` unit.
    """
    kind = normalize_bin_storage_kind(storage_kind)
    uom = entered_uom.strip()
    if kind == BIN_STORAGE_GENERAL:
        return

    if kind == BIN_STORAGE_SACK_STORAGE:
        if uom == SACK_UOM_CODE or entered_uom_type_code == "mass":
            return
        raise BinEntryUomMismatchError(
            message=f"Sack storage bins require 'sack' or a mass unit, not '{uom}'",
            details={"storage_kind": kind, "entered_uom": uom, "operation": operation},
        )

    if kind == BIN_STORAGE_HOPPER:
        fixed = (capacity_uom or "").strip()
        if not fixed:
            raise BinEntryUomMismatchError(
                message="Hopper is missing its fixed capacity_uom",
                details={"storage_kind": kind, "entered_uom": uom, "operation": operation},
            )
        if operation in {"consume", "count"}:
            if uom != fixed:
                raise BinEntryUomMismatchError(
                    message=f"Hopper requires its fixed unit '{fixed}' for {operation}, not '{uom}'",
                    details={
                        "storage_kind": kind,
                        "fixed_uom": fixed,
                        "entered_uom": uom,
                        "operation": operation,
                    },
                )
            return
        if operation in {"receive", "transfer_in"}:
            if uom in {fixed, SACK_UOM_CODE} or entered_uom_type_code == "mass":
                return
            if capacity_uom_type_code == "volume" and entered_uom_type_code == "volume":
                return
            raise BinEntryUomMismatchError(
                message=f"Hopper does not accept '{uom}' for {operation}",
                details={
                    "storage_kind": kind,
                    "fixed_uom": fixed,
                    "entered_uom": uom,
                    "operation": operation,
                },
            )
