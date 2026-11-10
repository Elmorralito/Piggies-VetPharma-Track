"""KPI arithmetic: cover, excess, waste rate, and comparisons."""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.insights.kpi import (
    COVER_AT_RISK,
    COVER_EXCESS,
    COVER_NO_RECENT_USE,
    COVER_OK,
    COVER_STOCK_OUT,
    assess_cover,
    average_daily_demand,
    days_of_cover,
    normalise_cover_limits,
    percent_change,
    pro_rata_value,
    purchased_vs_consumed,
    waste_rate,
)

D = Decimal


def test_ratios_are_unknown_not_zero_when_there_is_nothing_to_divide_by() -> None:
    assert average_daily_demand(D(60), 30) == D(2)
    assert average_daily_demand(D(60), 0) == 0
    assert average_daily_demand(D(60), -5) == 0
    assert days_of_cover(D(60), D(2)) == D(30)
    assert days_of_cover(D(60), D(0)) is None
    assert days_of_cover(D(-3), D(2)) == 0
    assert pro_rata_value(D(1000), part=D(20), whole=D(200)) == D(100)
    assert pro_rata_value(D(1000), part=D(20), whole=D(0)) == 0
    assert percent_change(D(150), D(100)) == D(50)
    assert percent_change(D(50), D(100)) == D(-50)
    assert percent_change(D(10), D(0)) is None
    assert purchased_vs_consumed(D(150), D(100)) == D("1.5")
    assert purchased_vs_consumed(D(150), D(0)) is None


def test_cover_status_follows_the_thresholds_at_and_around_each_boundary() -> None:
    cases = [
        (D(0), D(2), COVER_STOCK_OUT),
        (D(20), D(2), COVER_AT_RISK),  # 10 days < 14
        (D(28), D(2), COVER_OK),  # 14 days, boundary is not at risk
        (D(180), D(2), COVER_OK),  # 90 days, boundary is not excess
        (D(182), D(2), COVER_EXCESS),
        (D(500), D(0), COVER_NO_RECENT_USE),
        (D(0), D(0), COVER_NO_RECENT_USE),
    ]
    found = [
        (on_hand, demand, assess_cover(on_hand=on_hand, daily_demand=demand, min_days=D(14), max_days=D(90)).status)
        for on_hand, demand, _ in cases
    ]
    assert found == cases


def test_excess_is_what_sits_above_the_limit_and_idle_stock_is_never_excess() -> None:
    verdict = assess_cover(on_hand=D(200), daily_demand=D(2), min_days=D(14), max_days=D(90))
    assert (verdict.status, verdict.cover_days, verdict.excess_quantity) == (
        COVER_EXCESS,
        D(100),
        D(20),
    )  # 200 - 90 * 2

    idle = assess_cover(on_hand=D(10_000), daily_demand=D(0), min_days=D(14), max_days=D(90))
    assert (idle.status, idle.excess_quantity) == (COVER_NO_RECENT_USE, 0)

    assert normalise_cover_limits(D(100), D(60)) == (D(100), D(101))  # a site minimum above the maximum widens it
    assert normalise_cover_limits(D(14), D(90)) == (D(14), D(90))


def test_waste_rate_is_waste_over_everything_that_left_stock() -> None:
    rate = waste_rate(D(55), D(440))
    assert rate is not None
    assert round(rate, 2) == D("11.11")
    assert waste_rate(D(5), D(5), min_cost=D(100)) is None  # too small a base to mean anything
    assert waste_rate(D(0), D(0)) is None
    assert waste_rate(D(1), D(99), min_cost=D(100)) == D(1)
