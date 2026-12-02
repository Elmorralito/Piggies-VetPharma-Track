"""Order lines convert to the item's base unit with the same precedence receiving uses."""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.consumption_tracking.units import line_to_base_factor


def test_same_unit_is_unchanged() -> None:
    assert line_to_base_factor(line_uom="ea", base_uom="ea") == Decimal(1)


def test_sack_uses_the_items_sack_weight() -> None:
    assert line_to_base_factor(line_uom="sack", base_uom="kg", sack_weight=Decimal(25)) == Decimal(25)


def test_sack_without_weight_falls_back_to_unchanged() -> None:
    assert line_to_base_factor(line_uom="sack", base_uom="kg") == Decimal(1)
    assert line_to_base_factor(line_uom="sack", base_uom="kg", sack_weight=Decimal(0)) == Decimal(1)


def test_catalog_conversion_beats_constants() -> None:
    conversions = {("box", "ea"): Decimal(12)}
    assert line_to_base_factor(line_uom="box", base_uom="ea", conversions=conversions) == Decimal(12)


def test_mass_and_volume_constants() -> None:
    assert line_to_base_factor(line_uom="ton", base_uom="kg") == Decimal(1000)
    assert line_to_base_factor(line_uom="g", base_uom="kg") == Decimal("0.001")
    assert line_to_base_factor(line_uom="ml", base_uom="L") == Decimal("0.001")


def test_unconvertible_unit_keeps_factor_one() -> None:
    assert line_to_base_factor(line_uom="box", base_uom="ea") == Decimal(1)
