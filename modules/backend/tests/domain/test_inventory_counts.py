"""Domain rules for physical counts (FR-6.1–6.4)."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.counts import (
    STATUS_CLOSED,
    STATUS_OPEN,
    CountAdjustmentAuditError,
    CountStateConflictError,
    ZeroVarianceAdjustmentError,
    assert_can_adjust_closed_line,
    assert_can_close,
    assert_can_edit_lines,
    derive_variance,
    next_status_on_close,
)


def test_derive_variance_is_counted_minus_expected() -> None:
    assert derive_variance(counted_qty=Decimal("8"), expected_qty=Decimal("10")) == Decimal("-2")
    assert derive_variance(counted_qty=Decimal("12"), expected_qty=Decimal("10")) == Decimal("2")
    assert derive_variance(counted_qty=Decimal("10"), expected_qty=Decimal("10")) == Decimal("0")


def test_close_only_from_open() -> None:
    assert next_status_on_close(current_status=STATUS_OPEN) == STATUS_CLOSED
    with pytest.raises(CountStateConflictError):
        assert_can_close(current_status=STATUS_CLOSED)


def test_edit_lines_only_while_open() -> None:
    assert_can_edit_lines(current_status=STATUS_OPEN)
    with pytest.raises(CountStateConflictError):
        assert_can_edit_lines(current_status=STATUS_CLOSED)


def test_zero_variance_adjustment_rejected() -> None:
    with pytest.raises(ZeroVarianceAdjustmentError) as exc:
        assert_can_adjust_closed_line(
            count_status=STATUS_CLOSED,
            counted_qty=Decimal("10"),
            expected_qty=Decimal("10"),
            reason_code="SHRINK",
            approved_by_user_id=uuid4(),
            actor_user_id=uuid4(),
        )
    assert exc.value.error_code == "ZERO_VARIANCE_ADJUSTMENT"


def test_adjust_requires_closed_and_audit_fields() -> None:
    with pytest.raises(CountStateConflictError):
        assert_can_adjust_closed_line(
            count_status=STATUS_OPEN,
            counted_qty=Decimal("8"),
            expected_qty=Decimal("10"),
            reason_code="SHRINK",
            approved_by_user_id=uuid4(),
            actor_user_id=uuid4(),
        )

    with pytest.raises(CountAdjustmentAuditError):
        assert_can_adjust_closed_line(
            count_status=STATUS_CLOSED,
            counted_qty=Decimal("8"),
            expected_qty=Decimal("10"),
            reason_code="  ",
            approved_by_user_id=uuid4(),
            actor_user_id=uuid4(),
        )


def test_adjust_returns_non_zero_variance() -> None:
    variance = assert_can_adjust_closed_line(
        count_status=STATUS_CLOSED,
        counted_qty=Decimal("8"),
        expected_qty=Decimal("10"),
        reason_code="SHRINK",
        approved_by_user_id=uuid4(),
        actor_user_id=uuid4(),
    )
    assert variance == Decimal("-2")
