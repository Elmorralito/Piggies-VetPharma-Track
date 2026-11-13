"""Read-time currency conversion. Ledger costs stay in the currency written at receipt."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

_QUANTUM = Decimal("0.000001")


@dataclass(frozen=True, slots=True)
class FxRateQuote:
    """One append-only quote. A later ``created_at`` on the same day supersedes an earlier one."""

    from_currency: str
    to_currency: str
    rate: Decimal
    effective_on: date
    created_at: datetime


def rate_on(rates: tuple[FxRateQuote, ...], *, source: str, target: str, on: date) -> Decimal | None:
    """The rate effective on ``on``: same currency is 1; otherwise the latest quote on or before that day."""
    if source == target:
        return Decimal(1)
    chosen: FxRateQuote | None = None
    for quote in rates:
        if quote.from_currency != source or quote.to_currency != target or quote.effective_on > on:
            continue
        if chosen is None or (quote.effective_on, quote.created_at) > (chosen.effective_on, chosen.created_at):
            chosen = quote
    return None if chosen is None else chosen.rate


@dataclass(frozen=True, slots=True)
class ValuedSlice:
    """Money of one movement, in one currency, sharing one receipt date."""

    movement_type: str
    currency: str | None
    receipt_on: date
    amount: Decimal


@dataclass(frozen=True, slots=True)
class ConvertedTotal:
    """A reporting-currency total, plus the source currencies that had no rate."""

    amount: Decimal | None
    unconverted: tuple[str, ...]


def convert_total(
    slices: tuple[ValuedSlice, ...],
    rates: tuple[FxRateQuote, ...],
    *,
    movement_type: str,
    target: str,
) -> ConvertedTotal:
    """Sum slices of ``movement_type`` into ``target``. Amounts without a rate stay out of the sum."""
    total = Decimal(0)
    seen = False
    missing: set[str] = set()
    for sliver in slices:
        if sliver.movement_type != movement_type:
            continue
        if sliver.currency is None:
            missing.add("uncosted")
            continue
        rate = rate_on(rates, source=sliver.currency, target=target, on=sliver.receipt_on)
        if rate is None:
            missing.add(sliver.currency)
            continue
        seen = True
        total += sliver.amount * rate
    if not seen:
        return ConvertedTotal(amount=None, unconverted=tuple(sorted(missing)))
    return ConvertedTotal(amount=total.quantize(_QUANTUM), unconverted=tuple(sorted(missing)))
