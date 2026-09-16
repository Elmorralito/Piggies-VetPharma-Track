"""Pure domain tests for replenishment reorder math and status rules (FR-7.x)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.replenishment import (
    STATUS_APPROVED,
    STATUS_DISPATCHED,
    STATUS_DRAFT,
    STATUS_REJECTED,
    DispatchNotApprovedError,
    InvalidStockPolicyInputError,
    ReplenishmentStateConflictError,
    StaleVersionError,
    assert_can_approve,
    assert_can_dispatch,
    derive_reorder_point,
    is_reorder_breached,
    next_version_after_decision,
    suggested_replenishment_qty,
)


def test_derive_reorder_point_is_demand_times_lead_plus_safety() -> None:
    assert derive_reorder_point(
        average_daily_demand=Decimal("10"),
        lead_time_days=Decimal("3"),
        safety_stock=Decimal("5"),
    ) == Decimal("35")


def test_derive_reorder_point_rejects_negative_inputs() -> None:
    with pytest.raises(InvalidStockPolicyInputError):
        derive_reorder_point(
            average_daily_demand=Decimal("-1"),
            lead_time_days=Decimal("1"),
            safety_stock=Decimal("0"),
        )


def test_breach_when_on_hand_at_or_below_reorder_point() -> None:
    assert is_reorder_breached(stock_on_hand=Decimal("35"), reorder_point=Decimal("35"))
    assert is_reorder_breached(stock_on_hand=Decimal("10"), reorder_point=Decimal("35"))
    assert not is_reorder_breached(stock_on_hand=Decimal("36"), reorder_point=Decimal("35"))


def test_suggested_qty_is_gap_to_reorder_point() -> None:
    assert suggested_replenishment_qty(
        stock_on_hand=Decimal("10"),
        average_daily_demand=Decimal("10"),
        lead_time_days=Decimal("3"),
        safety_stock=Decimal("5"),
    ) == Decimal("25")


def test_approve_requires_draft_and_matching_version() -> None:
    assert_can_approve(
        current_status=STATUS_DRAFT,
        current_version=1,
        expected_version=1,
    )
    with pytest.raises(StaleVersionError) as stale:
        assert_can_approve(
            current_status=STATUS_DRAFT,
            current_version=2,
            expected_version=1,
        )
    assert stale.value.error_code == "STALE_VERSION"
    # Concurrent loser: winner already approved and bumped version → STALE_VERSION
    with pytest.raises(StaleVersionError):
        assert_can_approve(
            current_status=STATUS_APPROVED,
            current_version=2,
            expected_version=1,
        )
    # Same version but no longer draft → state conflict
    with pytest.raises(ReplenishmentStateConflictError):
        assert_can_approve(
            current_status=STATUS_APPROVED,
            current_version=1,
            expected_version=1,
        )


def test_dispatch_requires_approved_status() -> None:
    assert_can_dispatch(current_status=STATUS_APPROVED)
    with pytest.raises(DispatchNotApprovedError) as denied:
        assert_can_dispatch(current_status=STATUS_DRAFT)
    assert denied.value.error_code == "DISPATCH_NOT_APPROVED"
    with pytest.raises(DispatchNotApprovedError):
        assert_can_dispatch(current_status=STATUS_REJECTED)
    with pytest.raises(DispatchNotApprovedError):
        assert_can_dispatch(current_status=STATUS_DISPATCHED)


def test_reject_and_next_status_helpers() -> None:
    from piggies_vetpharma_track.domain.replenishment import (
        assert_can_reject,
        next_status_on_approve,
        next_status_on_dispatch,
        next_status_on_reject,
    )

    assert (
        next_status_on_approve(
            current_status=STATUS_DRAFT,
            current_version=1,
            expected_version=1,
        )
        == STATUS_APPROVED
    )
    assert (
        next_status_on_reject(
            current_status=STATUS_DRAFT,
            current_version=1,
            expected_version=1,
        )
        == STATUS_REJECTED
    )
    assert next_status_on_dispatch(current_status=STATUS_APPROVED) == STATUS_DISPATCHED

    assert_can_reject(
        current_status=STATUS_DRAFT,
        current_version=1,
        expected_version=1,
    )
    with pytest.raises(StaleVersionError):
        assert_can_reject(
            current_status=STATUS_DRAFT,
            current_version=2,
            expected_version=1,
        )
    with pytest.raises(ReplenishmentStateConflictError):
        assert_can_reject(
            current_status=STATUS_APPROVED,
            current_version=1,
            expected_version=1,
        )


def test_version_bumps_after_decision() -> None:
    assert next_version_after_decision(current_version=1) == 2
