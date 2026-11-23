"""Pure domain read-model calculations for feed storage breakdown, hopper fill, and control signals."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.domain.feed_mill.storage_mode import (
    BIN_STORAGE_GENERAL,
    BIN_STORAGE_HOPPER,
    BIN_STORAGE_SACK_STORAGE,
)
from piggies_vetpharma_track.domain.feed_mill.weight import (
    MASS_TO_KG,
    VOLUME_TO_L,
    convert_mass,
    quantize_weight,
    to_litres,
    to_sacks_and_remainder,
)

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


@dataclass(frozen=True, slots=True)
class HopperItemWeightInput:
    """One feed item held inside a hopper bin."""

    item_id: UUID
    weight: Decimal
    base_uom: str
    bulk_density: Decimal | None = None


@dataclass(frozen=True, slots=True)
class HopperLevelSummary:  # pylint: disable=too-many-instance-attributes
    """Derived hopper fill in the hopper's fixed ``capacity_uom``.

    If a volume hopper holds any item with missing ``bulk_density``, ``fill_available``
    stays ``False`` and ``level``/``fill_pct`` stay ``None`` (fail closed, never zero).
    """

    capacity: Decimal | None
    capacity_uom: str | None
    capacity_kind: str | None
    level: Decimal | None
    fill_pct: Decimal | None
    fill_available: bool
    mixed_items: int
    missing_density_item_ids: tuple[UUID, ...] = ()


@dataclass(frozen=True, slots=True)
class SackDerivedCount:
    """Derived whole sacks and open-sack remainder weight."""

    whole_sacks: int
    open_remainder: Decimal
    sack_weight: Decimal


@dataclass(frozen=True, slots=True)
class StorageKindWeightBreakdown:
    """Derived feed weights grouped by bin storage kind."""

    sack_storage_weight: Decimal
    weight_hopper_weight: Decimal
    volume_hopper_weight: Decimal
    general_weight: Decimal

    @property
    def total_weight(self) -> Decimal:
        """Total feed weight independent of physical storage container."""
        return quantize_weight(
            self.sack_storage_weight + self.weight_hopper_weight + self.volume_hopper_weight + self.general_weight
        )


@dataclass(frozen=True, slots=True)
class OverReceiptMetric:
    """Derived over-receipt (received minus ordered) in both weight and sacks."""

    ordered_weight: Decimal
    received_weight: Decimal
    over_receipt_weight: Decimal
    ordered_sacks: Decimal | None = None
    received_sacks: Decimal | None = None
    over_receipt_sacks: Decimal | None = None


def summarize_sack_stock(*, weight: Decimal, sack_weight: Decimal | None) -> SackDerivedCount | None:
    """Derive whole sacks + open remainder when ``sack_weight`` is configured."""
    if sack_weight is None or sack_weight <= _ZERO:
        return None
    whole, remainder = to_sacks_and_remainder(weight=weight, sack_weight=sack_weight)
    return SackDerivedCount(
        whole_sacks=whole,
        open_remainder=remainder,
        sack_weight=quantize_weight(sack_weight),
    )


def hopper_capacity_kind(capacity_uom: str | None) -> str | None:
    """Return ``'mass'`` or ``'volume'`` for a hopper's fixed capacity UoM."""
    unit = (capacity_uom or "").strip()
    if unit in MASS_TO_KG:
        return "mass"
    if unit in VOLUME_TO_L:
        return "volume"
    return None


def compute_hopper_level(
    *,
    items: Sequence[HopperItemWeightInput],
    capacity: Decimal | None,
    capacity_uom: str | None,
) -> HopperLevelSummary:
    """Derive fill level and percentage for a weight or volume hopper."""
    kind = hopper_capacity_kind(capacity_uom)
    positive_items = [item for item in items if item.weight > _ZERO]
    mixed_count = len(positive_items)
    if capacity is None or capacity <= _ZERO or capacity_uom is None or kind is None:
        return HopperLevelSummary(
            capacity=capacity,
            capacity_uom=capacity_uom,
            capacity_kind=kind,
            level=None,
            fill_pct=None,
            fill_available=False,
            mixed_items=mixed_count,
        )

    unit = capacity_uom.strip()
    if kind == "mass":
        level = quantize_weight(
            sum(
                (convert_mass(quantity=item.weight, from_uom=item.base_uom, to_uom=unit) for item in positive_items),
                _ZERO,
            )
        )
        fill_pct = quantize_weight((level / capacity) * _HUNDRED)
        return HopperLevelSummary(
            capacity=quantize_weight(capacity),
            capacity_uom=unit,
            capacity_kind="mass",
            level=level,
            fill_pct=fill_pct,
            fill_available=True,
            mixed_items=mixed_count,
        )

    missing_density = tuple(
        item.item_id for item in positive_items if item.bulk_density is None or item.bulk_density <= _ZERO
    )
    if missing_density:
        return HopperLevelSummary(
            capacity=quantize_weight(capacity),
            capacity_uom=unit,
            capacity_kind="volume",
            level=None,
            fill_pct=None,
            fill_available=False,
            mixed_items=mixed_count,
            missing_density_item_ids=missing_density,
        )

    total_litres = sum(
        (
            to_litres(weight=item.weight, base_uom=item.base_uom, bulk_density=item.bulk_density)  # type: ignore[arg-type]
            for item in positive_items
        ),
        _ZERO,
    )
    level = quantize_weight(total_litres / VOLUME_TO_L[unit])
    fill_pct = quantize_weight((level / capacity) * _HUNDRED)
    return HopperLevelSummary(
        capacity=quantize_weight(capacity),
        capacity_uom=unit,
        capacity_kind="volume",
        level=level,
        fill_pct=fill_pct,
        fill_available=True,
        mixed_items=mixed_count,
    )


def classify_storage_bucket(*, storage_kind: str, capacity_uom: str | None) -> str:
    """Bucket a bin's weight into sack, weight_hopper, volume_hopper, or general."""
    if storage_kind == BIN_STORAGE_SACK_STORAGE:
        return BIN_STORAGE_SACK_STORAGE
    if storage_kind == BIN_STORAGE_HOPPER:
        return "volume_hopper" if hopper_capacity_kind(capacity_uom) == "volume" else "weight_hopper"
    return BIN_STORAGE_GENERAL


def compute_consume_purchase_ratio(*, consumed_weight: Decimal, received_weight: Decimal) -> Decimal | None:
    """Return ``consumed_weight / received_weight``, or ``None`` when nothing was received."""
    if received_weight <= _ZERO:
        return None
    return quantize_weight(max(_ZERO, consumed_weight) / received_weight)


def compute_cover_days(*, on_hand_weight: Decimal, avg_daily_consumed_weight: Decimal) -> Decimal | None:
    """Return ``on_hand_weight / avg_daily_consumed_weight``, or ``None`` with zero consumption."""
    if avg_daily_consumed_weight <= _ZERO:
        return None
    return quantize_weight(max(_ZERO, on_hand_weight) / avg_daily_consumed_weight)


def compute_over_receipt(
    *,
    ordered_qty: Decimal,
    received_qty: Decimal,
    item_base_uom: str,
    target_weight_uom: str,
    sack_weight: Decimal | None = None,
) -> OverReceiptMetric:
    """Derive ordered, received, and excess weights (and sacks when configured)."""
    ordered_w = convert_mass(quantity=ordered_qty, from_uom=item_base_uom, to_uom=target_weight_uom)
    received_w = convert_mass(quantity=received_qty, from_uom=item_base_uom, to_uom=target_weight_uom)
    delta_w = quantize_weight(received_w - ordered_w)
    if sack_weight is not None and sack_weight > _ZERO:
        ordered_s = quantize_weight(ordered_qty / sack_weight)
        received_s = quantize_weight(received_qty / sack_weight)
        delta_s = quantize_weight(received_s - ordered_s)
    else:
        ordered_s = None
        received_s = None
        delta_s = None
    return OverReceiptMetric(
        ordered_weight=ordered_w,
        received_weight=received_w,
        over_receipt_weight=delta_w,
        ordered_sacks=ordered_s,
        received_sacks=received_s,
        over_receipt_sacks=delta_s,
    )
