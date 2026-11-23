"""Unit tests for Phase 1 feed mill weight conversions, storage modes, and entry rules."""

from __future__ import annotations

from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.feed_mill import (
    BIN_STORAGE_GENERAL,
    BIN_STORAGE_HOPPER,
    BIN_STORAGE_SACK_STORAGE,
    STORAGE_MODE_BOTH,
    STORAGE_MODE_HOPPERS,
    STORAGE_MODE_SACKS,
    BinEntryUomMismatchError,
    BulkDensityMissingError,
    FeedWeightProfile,
    SackWeightMissingError,
    UomNotConvertibleError,
    assert_bin_kind_allowed_for_mode,
    assert_hopper_capacity_valid,
    assert_mode_allows_active_bin_kinds,
    convert_mass,
    normalize_bin_storage_kind,
    normalize_feed_storage_mode,
    resolve_effective_storage_mode,
    to_base_weight,
    to_litres,
    to_sacks_and_remainder,
    validate_bin_entry_uom,
)
from piggies_vetpharma_track.domain.location.errors import (
    HopperCapacityRequiredError,
    InvalidBinStorageKindError,
    InvalidFeedStorageModeError,
    StorageModeBinConflictError,
)


def test_worked_example_a_sack_warehouse() -> None:
    profile = FeedWeightProfile(
        base_uom="kg",
        sack_weight=Decimal("40"),
        bulk_density=Decimal("0.62"),
    )
    received = to_base_weight(quantity=Decimal("50"), entered_uom="sack", profile=profile)
    assert received.base_quantity == Decimal("2000.000000")
    assert received.base_uom == "kg"
    assert received.entered_quantity == Decimal("50.000000")
    assert received.entered_uom == "sack"
    assert received.conversion_factor == Decimal("40.000000")

    consumed_sacks = to_base_weight(quantity=Decimal("3"), entered_uom="sack", profile=profile)
    assert consumed_sacks.base_quantity == Decimal("120.000000")

    consumed_open = to_base_weight(quantity=Decimal("15"), entered_uom="kg", profile=profile)
    assert consumed_open.base_quantity == Decimal("15.000000")
    assert consumed_open.conversion_factor == Decimal("1.000000")

    remaining = received.base_quantity - consumed_sacks.base_quantity - consumed_open.base_quantity
    assert remaining == Decimal("1865.000000")
    whole_sacks, open_kg = to_sacks_and_remainder(weight=remaining, sack_weight=Decimal("40"))
    assert whole_sacks == 46
    assert open_kg == Decimal("25.000000")


def test_worked_example_b_weight_hopper() -> None:
    profile = FeedWeightProfile(
        base_uom="kg",
        sack_weight=Decimal("40"),
        bulk_density=Decimal("0.62"),
    )
    bulk = to_base_weight(quantity=Decimal("2.5"), entered_uom="ton", profile=profile)
    assert bulk.base_quantity == Decimal("2500.000000")
    assert bulk.entered_uom == "ton"
    assert bulk.conversion_factor == Decimal("1000.000000")

    consumed = to_base_weight(quantity=Decimal("400"), entered_uom="kg", profile=profile)
    assert bulk.base_quantity - consumed.base_quantity == Decimal("2100.000000")


def test_worked_example_c_volume_hopper() -> None:
    profile = FeedWeightProfile(
        base_uom="kg",
        sack_weight=Decimal("40"),
        bulk_density=Decimal("0.62"),
    )
    litres = to_litres(weight=Decimal("1600"), base_uom="kg", bulk_density=Decimal("0.62"))
    assert litres == Decimal("2580.645161")

    counted = to_base_weight(quantity=Decimal("2400"), entered_uom="L", profile=profile)
    assert counted.base_quantity == Decimal("1488.000000")
    assert counted.conversion_factor == Decimal("0.620000")

    consumed = to_base_weight(quantity=Decimal("500"), entered_uom="L", profile=profile)
    assert consumed.base_quantity == Decimal("310.000000")

    m3_load = to_base_weight(quantity=Decimal("2"), entered_uom="m3", profile=profile)
    assert m3_load.base_quantity == Decimal("1240.000000")
    assert m3_load.conversion_factor == Decimal("620.000000")


def test_mass_conversion_and_override_precedence() -> None:
    profile = FeedWeightProfile(base_uom="kg", sack_weight=Decimal("40"))
    lbs = to_base_weight(quantity=Decimal("100"), entered_uom="lb", profile=profile)
    assert lbs.base_quantity == Decimal("45.359237")
    assert convert_mass(quantity=Decimal("5000"), from_uom="kg", to_uom="ton") == Decimal("5.000000")

    overridden = to_base_weight(
        quantity=Decimal("2"),
        entered_uom="ton",
        profile=profile,
        conversions={("ton", "kg"): Decimal("907.184740")},
    )
    assert overridden.base_quantity == Decimal("1814.369480")


def test_missing_conversion_attributes_fail_closed() -> None:
    with pytest.raises(SackWeightMissingError):
        to_base_weight(
            quantity=Decimal("10"),
            entered_uom="sack",
            profile=FeedWeightProfile(base_uom="kg", sack_weight=None),
        )

    with pytest.raises(BulkDensityMissingError):
        to_base_weight(
            quantity=Decimal("100"),
            entered_uom="L",
            profile=FeedWeightProfile(base_uom="kg", bulk_density=None),
        )

    with pytest.raises(UomNotConvertibleError):
        to_base_weight(
            quantity=Decimal("5"),
            entered_uom="ea",
            profile=FeedWeightProfile(base_uom="kg"),
        )


def test_storage_mode_inheritance_and_bin_kind_validation() -> None:
    eff, inherited = resolve_effective_storage_mode(site_mode=STORAGE_MODE_SACKS, barn_mode=None)
    assert eff == STORAGE_MODE_SACKS
    assert inherited is True

    eff_override, inherited_override = resolve_effective_storage_mode(
        site_mode=STORAGE_MODE_SACKS,
        barn_mode=STORAGE_MODE_BOTH,
    )
    assert eff_override == STORAGE_MODE_BOTH
    assert inherited_override is False

    assert normalize_feed_storage_mode(" SACKS ") == STORAGE_MODE_SACKS
    assert normalize_bin_storage_kind(None) == BIN_STORAGE_GENERAL

    with pytest.raises(InvalidFeedStorageModeError):
        normalize_feed_storage_mode("silos")

    with pytest.raises(InvalidBinStorageKindError):
        normalize_bin_storage_kind("vat")

    assert_bin_kind_allowed_for_mode(storage_kind=BIN_STORAGE_GENERAL, effective_mode=STORAGE_MODE_SACKS)
    assert_bin_kind_allowed_for_mode(storage_kind=BIN_STORAGE_SACK_STORAGE, effective_mode=STORAGE_MODE_SACKS)
    assert_bin_kind_allowed_for_mode(storage_kind=BIN_STORAGE_HOPPER, effective_mode=STORAGE_MODE_HOPPERS)

    with pytest.raises(StorageModeBinConflictError):
        assert_bin_kind_allowed_for_mode(storage_kind=BIN_STORAGE_HOPPER, effective_mode=STORAGE_MODE_SACKS)

    with pytest.raises(StorageModeBinConflictError):
        assert_mode_allows_active_bin_kinds(
            effective_mode=STORAGE_MODE_HOPPERS,
            active_bin_kinds=[BIN_STORAGE_GENERAL, BIN_STORAGE_SACK_STORAGE],
        )


def test_hopper_capacity_and_entry_unit_matrix() -> None:
    assert_hopper_capacity_valid(
        storage_kind=BIN_STORAGE_HOPPER,
        capacity_quantity=Decimal("4000"),
        capacity_uom="L",
        capacity_uom_type_code="volume",
    )
    with pytest.raises(HopperCapacityRequiredError):
        assert_hopper_capacity_valid(
            storage_kind=BIN_STORAGE_HOPPER,
            capacity_quantity=None,
            capacity_uom=None,
            capacity_uom_type_code=None,
        )
    with pytest.raises(HopperCapacityRequiredError):
        assert_hopper_capacity_valid(
            storage_kind=BIN_STORAGE_HOPPER,
            capacity_quantity=Decimal("10"),
            capacity_uom="ea",
            capacity_uom_type_code="count",
        )

    # Sack storage accepts sack or mass, rejects volume.
    validate_bin_entry_uom(
        storage_kind=BIN_STORAGE_SACK_STORAGE,
        capacity_uom=None,
        capacity_uom_type_code=None,
        entered_uom="sack",
        entered_uom_type_code="packaging",
        operation="consume",
    )
    with pytest.raises(BinEntryUomMismatchError):
        validate_bin_entry_uom(
            storage_kind=BIN_STORAGE_SACK_STORAGE,
            capacity_uom=None,
            capacity_uom_type_code=None,
            entered_uom="L",
            entered_uom_type_code="volume",
            operation="consume",
        )

    # Volume hopper (fixed L): accepts sack/mass/volume on receive, but requires exact L on consume/count.
    validate_bin_entry_uom(
        storage_kind=BIN_STORAGE_HOPPER,
        capacity_uom="L",
        capacity_uom_type_code="volume",
        entered_uom="sack",
        entered_uom_type_code="packaging",
        operation="receive",
    )
    validate_bin_entry_uom(
        storage_kind=BIN_STORAGE_HOPPER,
        capacity_uom="L",
        capacity_uom_type_code="volume",
        entered_uom="L",
        entered_uom_type_code="volume",
        operation="consume",
    )
    with pytest.raises(BinEntryUomMismatchError):
        validate_bin_entry_uom(
            storage_kind=BIN_STORAGE_HOPPER,
            capacity_uom="L",
            capacity_uom_type_code="volume",
            entered_uom="kg",
            entered_uom_type_code="mass",
            operation="consume",
        )
    with pytest.raises(BinEntryUomMismatchError):
        validate_bin_entry_uom(
            storage_kind=BIN_STORAGE_HOPPER,
            capacity_uom="kg",
            capacity_uom_type_code="mass",
            entered_uom="L",
            entered_uom_type_code="volume",
            operation="receive",
        )
