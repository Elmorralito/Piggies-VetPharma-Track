"""Inventory turnover for one range: consumed cost divided by the average of period-end values."""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

_QUANTUM = Decimal("0.000001")
BENCHMARK_LOW = Decimal(6)
BENCHMARK_HIGH = Decimal(12)
_SAMPLE_CAP = 12


def sample_dates(start: date, end: date, *, cap: int = _SAMPLE_CAP) -> tuple[date, ...]:
    """Month-ends inside the range, plus the range end. Only the most recent ``cap`` dates are kept."""
    if end < start:
        return ()
    found: list[date] = []
    year, month = start.year, start.month
    while True:
        last = date(year, month, monthrange(year, month)[1])
        if last > end:
            break
        if last >= start:
            found.append(last)
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
        if (year, month) > (end.year, end.month) and last >= end:
            break
    if end not in found:
        found.append(end)
    if len(found) > cap:
        found = found[-cap:]
    return tuple(found)


@dataclass(frozen=True, slots=True)
class TurnoverRatio:
    """The ratio for one currency over the selected range. The 6–12 band is a yearly label, not a second formula."""

    currency: str
    ratio: Decimal
    samples: int
    benchmark_low: Decimal = BENCHMARK_LOW
    benchmark_high: Decimal = BENCHMARK_HIGH


def turnover_ratios(
    consumed: tuple[tuple[str, Decimal], ...],
    samples: tuple[tuple[tuple[str, Decimal], ...], ...],
) -> tuple[TurnoverRatio, ...]:
    """``consumed`` and each sample are per-currency amounts. A currency with no positive average is omitted."""
    # Places in one sample are one inventory total. A date with no stock in a currency counts as zero.
    collapsed: list[dict[str, Decimal]] = []
    currencies: set[str] = set()
    for sample in samples:
        one: dict[str, Decimal] = {}
        for currency, amount in sample:
            one[currency] = one.get(currency, Decimal(0)) + amount
            currencies.add(currency)
        collapsed.append(one)
    totals = {
        currency: sum((one.get(currency, Decimal(0)) for one in collapsed), Decimal(0)) for currency in currencies
    }
    counts = {currency: len(collapsed) for currency in currencies}
    ratios: list[TurnoverRatio] = []
    for currency, amount in consumed:
        count = counts.get(currency, 0)
        if count == 0:
            continue
        average = totals[currency] / Decimal(count)
        if average <= 0:
            continue
        ratios.append(TurnoverRatio(currency=currency, ratio=(amount / average).quantize(_QUANTUM), samples=count))
    return tuple(sorted(ratios, key=lambda row: row.currency))
