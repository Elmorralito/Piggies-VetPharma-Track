"""Domain tests for VFD validity, dose limits, and withdrawal (FR-8.x)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.compliance import (
    DOSE_LIMIT_COMPARATOR,
    DoseLimitExceededError,
    DoseUomMismatchError,
    TreatmentFact,
    VfdNotApplicableError,
    VfdSnapshot,
    assert_dose_uom_matches,
    assert_dose_within_limit,
    assert_vfd_applicable_at,
    derive_withdrawal_clearance,
    is_dose_approaching_limit,
    is_vfd_expiring_soon,
    net_consumed_dose,
)


def _vfd(**overrides: object) -> VfdSnapshot:
    base = {
        "vfd_id": uuid4(),
        "item_id": uuid4(),
        "animal_group_id": uuid4(),
        "version": 1,
        "valid_from": datetime(2026, 1, 1, tzinfo=UTC),
        "valid_to": datetime(2026, 12, 31, tzinfo=UTC),
        "revoked_at": None,
    }
    base.update(overrides)
    return VfdSnapshot(**base)  # type: ignore[arg-type]


def test_vfd_applicable_inside_window() -> None:
    item_id = uuid4()
    vfd = _vfd(item_id=item_id)
    assert_vfd_applicable_at(
        vfd=vfd,
        item_id=item_id,
        occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
    )


def test_vfd_expired_at_transaction_time() -> None:
    item_id = uuid4()
    vfd = _vfd(item_id=item_id, valid_to=datetime(2026, 1, 31, tzinfo=UTC))
    with pytest.raises(VfdNotApplicableError) as exc:
        assert_vfd_applicable_at(
            vfd=vfd,
            item_id=item_id,
            occurred_at=datetime(2026, 2, 1, tzinfo=UTC),
        )
    assert exc.value.error_code == "VFD_NOT_APPLICABLE"


def test_vfd_revoked_before_transaction() -> None:
    item_id = uuid4()
    vfd = _vfd(
        item_id=item_id,
        revoked_at=datetime(2026, 3, 1, tzinfo=UTC),
    )
    with pytest.raises(VfdNotApplicableError):
        assert_vfd_applicable_at(
            vfd=vfd,
            item_id=item_id,
            occurred_at=datetime(2026, 3, 2, tzinfo=UTC),
        )


def test_vfd_revoked_blocks_backdated_occurred_at() -> None:
    item_id = uuid4()
    vfd = _vfd(
        item_id=item_id,
        revoked_at=datetime(2026, 3, 1, tzinfo=UTC),
    )
    with pytest.raises(VfdNotApplicableError):
        assert_vfd_applicable_at(
            vfd=vfd,
            item_id=item_id,
            occurred_at=datetime(2026, 2, 15, tzinfo=UTC),
        )


def test_vfd_expired_blocks_backdated_occurred_at() -> None:
    item_id = uuid4()
    vfd = _vfd(item_id=item_id, valid_to=datetime(2026, 1, 31, tzinfo=UTC))
    with pytest.raises(VfdNotApplicableError):
        assert_vfd_applicable_at(
            vfd=vfd,
            item_id=item_id,
            occurred_at=datetime(2026, 1, 15, tzinfo=UTC),
            evaluated_at=datetime(2026, 2, 5, tzinfo=UTC),
        )


def test_vfd_cross_site_and_inactive_animal_group_rejected() -> None:
    item_id = uuid4()
    site_a = uuid4()
    site_b = uuid4()
    vfd_cross = _vfd(item_id=item_id, animal_group_site_id=site_b, animal_group_is_active=True)
    with pytest.raises(VfdNotApplicableError):
        assert_vfd_applicable_at(
            vfd=vfd_cross,
            item_id=item_id,
            occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
            bin_site_id=site_a,
        )
    vfd_inactive = _vfd(item_id=item_id, animal_group_site_id=site_a, animal_group_is_active=False)
    with pytest.raises(VfdNotApplicableError):
        assert_vfd_applicable_at(
            vfd=vfd_inactive,
            item_id=item_id,
            occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
            bin_site_id=site_a,
        )


def test_exact_dose_limit_is_legal_dec3() -> None:
    assert DOSE_LIMIT_COMPARATOR == "gt"
    assert_dose_within_limit(
        already_consumed=Decimal("90"),
        requested=Decimal("10"),
        dose_limit=Decimal("100"),
    )


def test_dose_uom_must_match() -> None:
    assert_dose_uom_matches(request_uom="mg", vfd_dose_uom="MG")
    with pytest.raises(DoseUomMismatchError):
        assert_dose_uom_matches(request_uom="kg", vfd_dose_uom="mg")


def test_dose_overshoot_rejected() -> None:
    with pytest.raises(DoseLimitExceededError) as exc:
        assert_dose_within_limit(
            already_consumed=Decimal("90"),
            requested=Decimal("11"),
            dose_limit=Decimal("100"),
        )
    assert exc.value.details["projected"] == "101"
    assert exc.value.details["dose_limit"] == "100"


def test_net_consumed_includes_offsetting_corrections() -> None:
    # consumption -40, correction +10 → net consumed 30
    assert net_consumed_dose(
        signed_ledger_quantities=[Decimal("-40"), Decimal("10")],
    ) == Decimal("30")


def test_dose_approaching_threshold() -> None:
    assert is_dose_approaching_limit(
        consumed=Decimal("80"),
        dose_limit=Decimal("100"),
        threshold_ratio=Decimal("0.8"),
    )
    assert not is_dose_approaching_limit(
        consumed=Decimal("79"),
        dose_limit=Decimal("100"),
        threshold_ratio=Decimal("0.8"),
    )
    assert not is_dose_approaching_limit(
        consumed=Decimal("1"),
        dose_limit=Decimal("0"),
        threshold_ratio=Decimal("0.8"),
    )
    with pytest.raises(ValueError):
        is_dose_approaching_limit(
            consumed=Decimal("1"),
            dose_limit=Decimal("10"),
            threshold_ratio=Decimal("0"),
        )
    with pytest.raises(ValueError):
        assert_dose_within_limit(
            already_consumed=Decimal("0"),
            requested=Decimal("0"),
            dose_limit=Decimal("10"),
        )
    with pytest.raises(ValueError):
        assert_dose_within_limit(
            already_consumed=Decimal("0"),
            requested=Decimal("1"),
            dose_limit=Decimal("-1"),
        )


def test_withdrawal_clearance_uses_farm_local_dates() -> None:
    # 2026-06-01 23:00 UTC = 2026-06-01 evening in America/Chicago (CDT, UTC-5)
    # Same instant is still June 1 locally; +7 days → clear June 8.
    treatments = [
        TreatmentFact(
            occurred_at=datetime(2026, 6, 1, 23, 0, tzinfo=UTC),
            withdrawal_days=7,
        )
    ]
    clearance = derive_withdrawal_clearance(
        treatments=treatments,
        timezone_name="America/Chicago",
        as_of=datetime(2026, 6, 8, 12, 0, tzinfo=UTC),
    )
    assert clearance.last_treatment_date.isoformat() == "2026-06-01"
    assert clearance.clear_date.isoformat() == "2026-06-08"
    assert clearance.is_clear_now is True


def test_withdrawal_not_clear_before_clear_date() -> None:
    treatments = [
        TreatmentFact(
            occurred_at=datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
            withdrawal_days=14,
        )
    ]
    clearance = derive_withdrawal_clearance(
        treatments=treatments,
        timezone_name="UTC",
        as_of=datetime(2026, 6, 10, tzinfo=UTC),
    )
    assert clearance.clear_date.isoformat() == "2026-06-15"
    assert clearance.is_clear_now is False


def test_vfd_expiring_soon_window() -> None:
    as_of = datetime(2026, 9, 1, tzinfo=UTC)
    assert is_vfd_expiring_soon(
        valid_to=as_of + timedelta(days=10),
        as_of=as_of,
        within_days=14,
    )
    assert not is_vfd_expiring_soon(
        valid_to=as_of + timedelta(days=20),
        as_of=as_of,
        within_days=14,
    )
