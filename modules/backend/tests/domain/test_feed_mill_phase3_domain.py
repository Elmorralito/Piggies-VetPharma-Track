"""Phase 3 domain tests: lot-split leg pairing, hopper fill, worked totals, and control signals."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.consumption_tracking import (
    TRACKING_STATUS_ABOVE,
    TRACKING_STATUS_WITHIN,
    TrackingWindow,
    evaluate_metric,
)
from piggies_vetpharma_track.domain.feed_mill import (
    HopperItemWeightInput,
    StorageKindWeightBreakdown,
    compute_consume_purchase_ratio,
    compute_cover_days,
    compute_hopper_level,
    compute_over_receipt,
    summarize_sack_stock,
)
from piggies_vetpharma_track.domain.ledger.movement import MOVEMENT_TYPE_TRANSFER_IN, MOVEMENT_TYPE_TRANSFER_OUT
from piggies_vetpharma_track.domain.transfers import (
    TransferLegFact,
    UnpairedTransferLegsError,
    assert_paired_transfer_legs,
)


def test_paired_transfer_legs_allows_child_lot_split_only_with_parent_link() -> None:
    item_id = uuid4()
    src_bin = uuid4()
    dst_bin = uuid4()
    parent_lot = uuid4()
    child_lot = uuid4()
    qty = Decimal("400.000000")

    outbound = TransferLegFact(uuid4(), MOVEMENT_TYPE_TRANSFER_OUT, item_id, src_bin, parent_lot, -qty)
    inbound = TransferLegFact(uuid4(), MOVEMENT_TYPE_TRANSFER_IN, item_id, dst_bin, child_lot, qty)

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=src_bin,
            destination_bin_id=dst_bin,
            lot_id=parent_lot,
            quantity=qty,
            outbound=outbound,
            inbound=inbound,
            inbound_lot_parent_id=None,
        )

    assert_paired_transfer_legs(
        item_id=item_id,
        source_bin_id=src_bin,
        destination_bin_id=dst_bin,
        lot_id=parent_lot,
        quantity=qty,
        outbound=outbound,
        inbound=inbound,
        inbound_lot_parent_id=parent_lot,
    )


def test_hopper_fill_mixed_items_and_missing_density_fail_closed() -> None:
    item_a = uuid4()
    item_b = uuid4()

    vol_ok = compute_hopper_level(
        items=(
            HopperItemWeightInput(item_id=item_a, weight=Decimal("1240"), base_uom="kg", bulk_density=Decimal("0.62")),
            HopperItemWeightInput(item_id=item_b, weight=Decimal("500"), base_uom="kg", bulk_density=Decimal("0.50")),
        ),
        capacity=Decimal("4000"),
        capacity_uom="L",
    )
    assert vol_ok.fill_available is True
    assert vol_ok.mixed_items == 2
    assert vol_ok.level == Decimal("3000.000000")
    assert vol_ok.fill_pct == Decimal("75.000000")

    vol_missing = compute_hopper_level(
        items=(
            HopperItemWeightInput(item_id=item_a, weight=Decimal("1240"), base_uom="kg", bulk_density=Decimal("0.62")),
            HopperItemWeightInput(item_id=item_b, weight=Decimal("100"), base_uom="kg", bulk_density=None),
        ),
        capacity=Decimal("4000"),
        capacity_uom="L",
    )
    assert vol_missing.fill_available is False
    assert vol_missing.level is None
    assert vol_missing.fill_pct is None
    assert vol_missing.missing_density_item_ids == (item_b,)


def test_worked_examples_sack_count_breakdown_and_signals() -> None:
    sacks = summarize_sack_stock(weight=Decimal("1865"), sack_weight=Decimal("40"))
    assert sacks is not None
    assert sacks.whole_sacks == 46
    assert sacks.open_remainder == Decimal("25.000000")

    breakdown = StorageKindWeightBreakdown(
        sack_storage_weight=Decimal("1865"),
        weight_hopper_weight=Decimal("2100"),
        volume_hopper_weight=Decimal("1488"),
        general_weight=Decimal("0"),
    )
    assert breakdown.total_weight == Decimal("5453.000000")

    over = compute_over_receipt(
        ordered_qty=Decimal("1800"),
        received_qty=Decimal("2000"),
        item_base_uom="kg",
        target_weight_uom="kg",
        sack_weight=Decimal("40"),
    )
    assert over.over_receipt_weight == Decimal("200.000000")
    assert over.over_receipt_sacks == Decimal("5.000000")

    ratio = compute_consume_purchase_ratio(consumed_weight=Decimal("1500"), received_weight=Decimal("1000"))
    assert ratio == Decimal("1.500000")
    assert compute_cover_days(on_hand_weight=Decimal("1400"), avg_daily_consumed_weight=Decimal("200")) == Decimal(
        "7.000000"
    )

    window = TrackingWindow(
        granularity="month",
        lookback_periods=3,
        tolerance_mode="percent",
        tolerance_value=Decimal(25),
    )
    within = evaluate_metric(
        current=Decimal("1.00"),
        history=(Decimal("0.95"), Decimal("1.05"), Decimal("1.00")),
        window=window,
        period_complete=False,
    )
    above = evaluate_metric(
        current=Decimal("1.40"),
        history=(Decimal("0.95"), Decimal("1.05"), Decimal("1.00")),
        window=window,
        period_complete=False,
    )
    assert within.status == TRACKING_STATUS_WITHIN
    assert above.status == TRACKING_STATUS_ABOVE
