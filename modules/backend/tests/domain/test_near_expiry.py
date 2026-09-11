"""Domain unit tests for near-expiry detection."""

from __future__ import annotations

from datetime import date

import pytest

from piggies_vetpharma_track.domain.lots import is_nearing_expiry


def test_nearing_expiry_inclusive_window() -> None:
    as_of = date(2026, 9, 10)
    assert is_nearing_expiry(expiry_date=date(2026, 9, 10), as_of=as_of, within_days=7)
    assert is_nearing_expiry(expiry_date=date(2026, 9, 17), as_of=as_of, within_days=7)
    assert not is_nearing_expiry(expiry_date=date(2026, 9, 18), as_of=as_of, within_days=7)
    assert not is_nearing_expiry(expiry_date=date(2026, 9, 9), as_of=as_of, within_days=7)


def test_missing_expiry_never_qualifies() -> None:
    assert not is_nearing_expiry(
        expiry_date=None,
        as_of=date(2026, 9, 10),
        within_days=30,
    )


def test_within_days_must_be_non_negative() -> None:
    with pytest.raises(ValueError):
        is_nearing_expiry(
            expiry_date=date(2026, 9, 10),
            as_of=date(2026, 9, 10),
            within_days=-1,
        )
