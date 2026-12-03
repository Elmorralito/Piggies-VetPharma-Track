"""Receipt totals reconciliation: merchandise lines must explain the printed footer.

Rule (strategy, Controls): merchandise line totals, plus tax, freight, and charges, minus discounts
and retentions, must explain the payable total. An unexplained variance blocks PO opening. Money is
compared in whole COP after integer normalization, with tolerance 0 (DEC-RI-8). Units printed as
``TOTAL UNIDADES`` must equal the quantity sum.

Footer amounts are read from extracted line text. Supplier layouts put these labels mid-line, after
bank text or column headers, so matching is not anchored to the start of a line. A value is read only
when its label is followed directly by an amount. Column headers (``VALORTOTAL``) and account balances
(``SALDO: $ …``) are never totals.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import MerchandiseLine, parse_printed_amount

TOTALS_NOT_RECONCILED = "TOTALS_NOT_RECONCILED"
UNITS_NOT_RECONCILED = "UNITS_NOT_RECONCILED"
RECONCILIATION_CODES: frozenset[str] = frozenset({TOTALS_NOT_RECONCILED, UNITS_NOT_RECONCILED})

# Label, optional colon, optional ``$``, then the amount. Anything else after a label is not a value.
_SEP = r"\s*:?\s*\$?\s*"
_AMOUNT = r"(?P<amount>\d[\d.,]*\d|\d)"
_BASE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bTOTAL\s+BRUTO\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bImporte\s+base\b" + _SEP + _AMOUNT, re.IGNORECASE),
)
_PAYABLE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bVR\.?\s*TOTAL\s+FACTURA(?:\s+COP)?\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bTOTAL\s+A\s+PAGAR\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bVALOR\s+TOTAL\b" + _SEP + _AMOUNT, re.IGNORECASE),
)
# Tax summary row: ``IVA 5,00% 619.220,80`` or ``IVA 5% $ 11.184,14``. Line rows print the rate first
# (``5% IVA $ …``) and carry no ``%`` after IVA, so they never match here.
_IVA_SUMMARY = re.compile(r"\bIVA\s+(?P<rate>\d{1,2}(?:[.,]\d{1,2})?)\s*%" + _SEP + _AMOUNT, re.IGNORECASE)
_UNITS = re.compile(r"\bTOTAL\s+UNIDADES\b\s*:?\s*(?P<units>\d+)\b", re.IGNORECASE)
_ADDITIVE = re.compile(r"\b(?:flete|cargos?)\b" + _SEP + _AMOUNT, re.IGNORECASE)
_SUBTRACTIVE = re.compile(
    r"\b(?:descuentos?|retenci[oó]n(?:\s+en\s+la\s+fuente)?)\b" + _SEP + _AMOUNT,
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class PrintedTotals:
    """Footer amounts as printed. ``None`` means the document did not print that component."""

    merchandise_base: Decimal | None = None
    iva: Decimal | None = None
    payable: Decimal | None = None
    units: int | None = None
    additive: Decimal = Decimal("0")
    subtractive: Decimal = Decimal("0")


def read_printed_totals(lines: Iterable[str]) -> PrintedTotals:
    """Footer components found in the document's line text. Pages may be passed in any order."""
    texts = tuple(lines)
    additive, subtractive = _adjustments(texts)
    return PrintedTotals(
        merchandise_base=_first_amount(texts, _BASE_PATTERNS),
        iva=_iva_total(texts),
        payable=_first_amount(texts, _PAYABLE_PATTERNS),
        units=_printed_units(texts),
        additive=additive,
        subtractive=subtractive,
    )


def reconcile_receipt_totals(lines: Sequence[MerchandiseLine], printed: PrintedTotals) -> tuple[str, ...]:
    """Codes for every check that fails. Empty when nothing printed can be contradicted."""
    codes: list[str] = []
    priced = [line for line in lines if line.unit_cost is not None]
    if _has_money_totals(printed) and len(priced) != len(lines):
        # A row without a unit price cannot be part of an explained total.
        codes.append(TOTALS_NOT_RECONCILED)
    elif _has_money_totals(printed):
        line_sum = sum((line.quantity * (line.unit_cost or Decimal(0)) for line in priced), Decimal("0"))
        if not _money_explained(line_sum, printed):
            codes.append(TOTALS_NOT_RECONCILED)
    if printed.units is not None and sum((line.quantity for line in lines), Decimal("0")) != Decimal(printed.units):
        codes.append(UNITS_NOT_RECONCILED)
    return tuple(codes)


def _has_money_totals(printed: PrintedTotals) -> bool:
    return printed.merchandise_base is not None or printed.payable is not None


def _money_explained(line_sum: Decimal, printed: PrintedTotals) -> bool:
    if printed.merchandise_base is not None and _whole(line_sum) != _whole(printed.merchandise_base):
        return False
    if printed.payable is None:
        return True
    base = printed.merchandise_base if printed.merchandise_base is not None else line_sum
    tax = printed.iva if printed.iva is not None else Decimal(0)
    expected = base + tax + printed.additive - printed.subtractive
    return _whole(expected) == _whole(printed.payable)


def _whole(value: Decimal) -> Decimal:
    """Integer normalization for COP (DEC-RI-8): round half up to whole pesos, then compare exactly."""
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _first_amount(texts: Sequence[str], patterns: tuple[re.Pattern[str], ...]) -> Decimal | None:
    for text in texts:
        for pattern in patterns:
            match = pattern.search(text)
            if match is None:
                continue
            value = parse_printed_amount(match.group("amount"))
            if value is not None:
                return value
    return None


def _iva_total(texts: Sequence[str]) -> Decimal | None:
    """One amount per printed rate (a repeated footer row does not count twice)."""
    by_rate: dict[Decimal, Decimal] = {}
    for text in texts:
        for match in _IVA_SUMMARY.finditer(text):
            value = parse_printed_amount(match.group("amount"))
            if value is None:
                continue
            rate = Decimal(match.group("rate").replace(",", "."))
            by_rate.setdefault(rate, value)
    if not by_rate:
        return None
    return sum(by_rate.values(), Decimal("0"))


def _printed_units(texts: Sequence[str]) -> int | None:
    for text in texts:
        match = _UNITS.search(text)
        if match is not None:
            return int(match.group("units"))
    return None


def _adjustments(texts: Sequence[str]) -> tuple[Decimal, Decimal]:
    """Freight and charges (added) and discounts and retentions (subtracted), each printed value once."""
    additive = Decimal("0")
    subtractive = Decimal("0")
    seen: set[tuple[str, Decimal]] = set()
    for text in texts:
        for kind, pattern in (("add", _ADDITIVE), ("sub", _SUBTRACTIVE)):
            for match in pattern.finditer(text):
                value = parse_printed_amount(match.group("amount"))
                if value is None or (kind, value) in seen:
                    continue
                seen.add((kind, value))
                if kind == "add":
                    additive += value
                else:
                    subtractive += value
    return additive, subtractive
