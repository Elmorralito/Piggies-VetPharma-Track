"""Exchange-rate selection and turnover, without a database."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from piggies_vetpharma_track.domain.insights.fx import FxRateQuote, ValuedSlice, convert_total, rate_on
from piggies_vetpharma_track.domain.insights.turnover import sample_dates, turnover_ratios

D = Decimal


def _quote(day: int, rate: str, *, created_hour: int = 1) -> FxRateQuote:
    return FxRateQuote(
        from_currency="USD",
        to_currency="EUR",
        rate=D(rate),
        effective_on=date(2026, 6, day),
        created_at=datetime(2026, 6, day, created_hour, tzinfo=UTC),
    )


def test_rate_uses_the_quote_effective_on_the_receipt_date() -> None:
    rates = (_quote(1, "2"), _quote(20, "9"))
    assert rate_on(rates, source="USD", target="EUR", on=date(2026, 6, 15)) == D("2")
    assert rate_on(rates, source="USD", target="EUR", on=date(2026, 6, 20)) == D("9")
    assert rate_on(rates, source="USD", target="USD", on=date(2026, 6, 15)) == D(1)
    assert rate_on(rates, source="USD", target="EUR", on=date(2026, 5, 1)) is None


def test_a_later_quote_on_the_same_day_wins_without_removing_the_earlier_one() -> None:
    rates = (_quote(1, "2", created_hour=1), _quote(1, "3", created_hour=4))
    assert rate_on(rates, source="USD", target="EUR", on=date(2026, 6, 1)) == D("3")


def test_missing_rates_stay_out_of_the_converted_total() -> None:
    slices = (
        ValuedSlice("receipt", "USD", date(2026, 6, 2), D("10")),
        ValuedSlice("receipt", "COP", date(2026, 6, 2), D("1000")),
    )
    converted = convert_total(slices, (_quote(1, "2"),), movement_type="receipt", target="EUR")
    assert converted.amount == D("20.000000")
    assert converted.unconverted == ("COP",)


def test_turnover_is_consumed_over_the_average_sample_and_the_cap_keeps_the_latest_dates() -> None:
    ratios = turnover_ratios((("USD", D("120")),), ((("USD", D("10")),), (("USD", D("30")),)))
    assert ratios[0].ratio == D("6.000000")
    assert ratios[0].benchmark_low == D(6)
    assert ratios[0].samples == 2
    assert turnover_ratios((("USD", D("10")),), ()) == ()

    days = sample_dates(date(2024, 1, 1), date(2025, 12, 31))
    assert len(days) == 12
    assert days[-1] == date(2025, 12, 31)
    assert sample_dates(date(2026, 6, 1), date(2026, 6, 30)) == (date(2026, 6, 30),)
