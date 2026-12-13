"""Receipt totals reconciliation: merchandise lines must explain the printed footer.

Rule (strategy, Controls): merchandise line totals, plus tax, freight, and charges, minus discounts
and retentions, must explain the payable total. Money is compared in whole COP after integer
normalization, with tolerance 0 (DEC-RI-8). ``TOTAL UNIDADES`` must equal the quantity sum, and
``TOTAL PESO`` must equal the weight of the rows (a row counted in sacks weighs sacks × sack weight).

The check never decides what a caller does with its result. It returns two kinds of codes:

- ``mismatches``: the footer contradicts the parsed rows.
- ``review``: the footer cannot confirm or deny the rows, or a value was filled in. The user reviews it.

Footer amounts are read from extracted line text. Supplier layouts put these labels mid-line, after
bank text or column headers, so matching is not anchored to the start of a line. A value is read only
when its label is followed directly by an amount. Column headers (``VALORTOTAL``) and account balances
(``SALDO: $ …``) are never totals.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal

from piggies_vetpharma_track.domain.feed_mill.weight import MASS_TO_KG
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import MerchandiseLine, parse_printed_amount

# Mismatches: the printed footer contradicts the rows.
TOTALS_NOT_RECONCILED = "TOTALS_NOT_RECONCILED"
UNITS_NOT_RECONCILED = "UNITS_NOT_RECONCILED"
WEIGHT_NOT_RECONCILED = "WEIGHT_NOT_RECONCILED"

# Review: nothing to contradict, or a value was filled in from the footer or the tenant IVA rate.
TOTALS_NOT_PRINTED = "TOTALS_NOT_PRINTED"
UNPRICED_LINES = "UNPRICED_LINES"
PRICE_FROM_TOTALS = "PRICE_FROM_TOTALS"
PRICE_ZERO_ASSUMED = "PRICE_ZERO_ASSUMED"
IVA_ESTIMATED = "IVA_ESTIMATED"
IVA_NOT_CONFIRMED = "IVA_NOT_CONFIRMED"
WEIGHT_NOT_VERIFIED = "WEIGHT_NOT_VERIFIED"
SACKS_SUGGESTED = "SACKS_SUGGESTED"
WEIGHT_PER_UNIT_NOT_SACK = "WEIGHT_PER_UNIT_NOT_SACK"
MANUAL_TOTALS_APPLIED = "MANUAL_TOTALS_APPLIED"

# How a row's price was settled when the row itself printed none (or printed it with IVA).
PRICE_NOTE_FROM_TOTALS = "from_totals"
PRICE_NOTE_ZERO = "zero"
PRICE_NOTE_IVA_REMOVED = "iva_removed"

_COST_PLACES = Decimal("0.000001")
_UNIT_PLACES = Decimal("0.01")
_WEIGHT_TOLERANCE_KG = Decimal("0.5")
# Feed sacks come in these sizes. A weight per unit within the tolerance of one reads as that sack.
SACK_SIZES_KG: tuple[Decimal, ...] = (Decimal("40"), Decimal("50"))
_SACK_TOLERANCE = Decimal("0.10")
_HUNDRED = Decimal("100")
# A printed tax is rounded to the peso (``10.238`` for ``10,237.96``), so a row is read within one peso.
_TAX_ROW_TOLERANCE = Decimal("1")
_ZERO = Decimal("0")

# Label, optional colon, optional ``$``, then the amount. Anything else after a label is not a value.
_SEP = r"\s*:?\s*\$?\s*"
_AMOUNT = r"(?P<amount>\d[\d.,]*\d|\d)"

_BASE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bTOTAL\s+BRUTO\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bImporte\s+base\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bTOTAL\s+Base\s+Imponible\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bSUBTOTAL\b" + _SEP + _AMOUNT, re.IGNORECASE),
)
_PAYABLE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bVR\.?\s*TOTAL\s+FACTURA(?:\s+COP)?\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bTOTAL\s+A\s+PAGAR\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"\bVALOR\s+TOTAL\b" + _SEP + _AMOUNT, re.IGNORECASE),
    re.compile(r"(?:^|\s)TOTAL\s*:\s*\$?\s*" + _AMOUNT, re.IGNORECASE),
    re.compile(r"^\s*TOTAL\s+\$?\s*" + _AMOUNT + r"\s*$", re.IGNORECASE),
)
# Tax summary row: ``IVA 5,00% 619.220,80`` or ``IVA 5% $ 11.184,14``. Line rows print the rate first
# (``5% IVA $ …``) and carry no ``%`` after IVA, so they never match here.
_IVA_SUMMARY = re.compile(r"\bIVA\s+(?P<rate>\d{1,2}(?:[.,]\d{1,2})?)\s*%" + _SEP + _AMOUNT, re.IGNORECASE)
# Standalone footer line ``IVA 10,237.96`` (Ivanagro) when no rate-tagged summary is present.
_IVA_STANDALONE = re.compile(r"^\s*IVA\b" + _SEP + _AMOUNT + r"\s*$", re.IGNORECASE)
# The Factory HKA tax summary: ``IVA : 19.00% 420.17 79.83`` is the rate, its base, and its tax.
_IVA_BASE_TAX = re.compile(
    r"\bIVA\s*:\s*(?P<rate>\d{1,2}(?:[.,]\d{1,2})?)\s*%\s+(?P<base>\d[\d.,]*)\s+(?P<tax>\d[\d.,]*)(?![\d.,])",
    re.IGNORECASE,
)
# Ivanagro tax table row under ``% BASE IVA TOTAL``: ``19 53.884 10.238 64.122``, or with right-column
# footer text on the same y-coordinate (``0 1.250.000 0 1.250.000 Productos con cadena frio``).
_TAX_TABLE_ROW = re.compile(
    r"^\s*(?P<rate>\d{1,2}(?:[.,]\d{1,2})?)\s*%?\s+"
    r"(?P<base>\d[\d.,]*)\s+(?P<tax>\d[\d.,]*)\s+(?P<total>\d[\d.,]*)"
    r"(?P<trailing>\s+(?![\d.,]).*)?$"
)
_KNOWN_TAX_TABLE_RATES: frozenset[Decimal] = frozenset(
    {Decimal("0"), Decimal("5"), Decimal("8"), Decimal("16"), Decimal("19")}
)
_TAX_TRAILING_MIN_BASE = Decimal("100")
_UNITS = re.compile(r"\bTOTAL\s+UNIDADES\b\s*:?\s*(?P<units>\d+)\b", re.IGNORECASE)
# ``TOTAL PESO 5.400,00`` or ``PESO TOTAL (KG): 5400``. Printed in kilograms.
_WEIGHT = re.compile(
    r"\b(?:TOTAL\s+PESO|PESO\s+TOTAL)\b(?:\s*\(?\s*(?:KGS?|KILOS?)\s*\)?)?" + _SEP + _AMOUNT,
    re.IGNORECASE,
)
_ADDITIVE = re.compile(r"\b(?:flete|cargos?)\b" + _SEP + _AMOUNT, re.IGNORECASE)
_DISCOUNT = re.compile(
    r"(?:\bdesc\.?\s*(?:%\s*\d{1,2}(?:[.,]\d{1,2})?|\d{1,2}(?:[.,]\d{1,2})?\s*%)(?::\s*|\s+)\$?\s*"
    r"|\b(?:descuentos?|desc\.?)\b" + _SEP + r")" + _AMOUNT,
    re.IGNORECASE,
)
_RETENTION = re.compile(
    r"\b(?:retenci[oó]n(?:\s+en\s+la\s+fuente)?|retenciones|retefuente|reteiva|reteica)\b" + _SEP + _AMOUNT,
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ReceiptTotalFormula:
    """Per-supplier sign coefficients for how a receipt total is computed.

    ``total = subtotal + discount_sign*discount + retention_sign*retention + iva_sign*iva``.

    Each sign is ``-1`` (subtract), ``0`` (ignore), or ``1`` (add).
    Default: ``total = Subtotal - total_discount_value - retention + total_IVA``.
    """

    discount_sign: int = -1
    retention_sign: int = -1
    iva_sign: int = 1

    def __post_init__(self) -> None:
        for name, val in (
            ("discount_sign", self.discount_sign),
            ("retention_sign", self.retention_sign),
            ("iva_sign", self.iva_sign),
        ):
            if val not in (-1, 0, 1):
                raise ValueError(f"{name} must be -1, 0, or 1; got {val}")

    def net_adjustment(self, printed: PrintedTotals) -> Decimal:
        """Combined adjustment (additive charges plus signed discount and retention)."""
        if printed.discount == 0 and printed.retention == 0 and printed.subtractive != 0:
            return printed.additive + Decimal(self.discount_sign) * printed.subtractive
        return (
            printed.additive
            + Decimal(self.discount_sign) * printed.discount
            + Decimal(self.retention_sign) * printed.retention
        )


DEFAULT_TOTAL_FORMULA = ReceiptTotalFormula()


@dataclass(frozen=True, slots=True)
class PrintedTotals:  # pylint: disable=too-many-instance-attributes
    """Footer amounts as printed. ``None`` means the document did not print that component."""

    merchandise_base: Decimal | None = None
    iva: Decimal | None = None
    payable: Decimal | None = None
    units: int | None = None
    weight_kg: Decimal | None = None
    additive: Decimal = Decimal("0")
    subtractive: Decimal = Decimal("0")
    discount: Decimal = Decimal("0")
    retention: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class ManualTotalsOverride:
    """Operator-entered invoice totals used when the PDF footer was misread or incomplete."""

    merchandise_base: Decimal | None = None
    iva: Decimal | None = None
    payable: Decimal | None = None
    subtractive: Decimal | None = None

    def has_values(self) -> bool:
        """True when at least one manual total was provided."""
        return (
            self.merchandise_base is not None
            or self.iva is not None
            or self.payable is not None
            or self.subtractive is not None
        )


@dataclass(frozen=True, slots=True)
class ReconciliationSummary:  # pylint: disable=too-many-instance-attributes
    """Figures compared during reconciliation so the UI can explain any discrepancy."""

    lines_sum: Decimal
    printed_base: Decimal | None = None
    printed_iva: Decimal | None = None
    printed_payable: Decimal | None = None
    printed_additive: Decimal = Decimal("0")
    printed_subtractive: Decimal = Decimal("0")
    printed_units: int | None = None
    lines_units: Decimal = Decimal("0")
    printed_weight_kg: Decimal | None = None
    lines_weight_kg: Decimal | None = None
    money_delta: Decimal | None = None
    used_manual_totals: bool = False


@dataclass(frozen=True, slots=True)
class SackSuggestion:
    """Units that weigh about one sack size each. Nothing is treated as sacks until the user confirms."""

    sack_weight_kg: Decimal
    units: Decimal
    weight_kg: Decimal


@dataclass(frozen=True, slots=True)
class ReceiptCheck:  # pylint: disable=too-many-instance-attributes
    """Outcome of checking the parsed rows against the footer.

    ``lines`` are the parsed rows with any price that was settled from the footer or IVA rate.
    ``price_notes`` maps a row index to how its price was settled. ``line_weights_kg`` is the weight
    of each row (``None`` when it cannot be known) and ``total_weight_kg`` is set only when every row
    has one.
    """

    lines: tuple[MerchandiseLine, ...]
    mismatches: tuple[str, ...] = ()
    review: tuple[str, ...] = ()
    price_notes: Mapping[int, str] = field(default_factory=dict)
    line_weights_kg: tuple[Decimal | None, ...] = ()
    total_weight_kg: Decimal | None = None
    estimated_iva: Decimal | None = None
    sack_suggestion: SackSuggestion | None = None
    reconciliation: ReconciliationSummary | None = None


def apply_manual_totals(
    printed: PrintedTotals,
    override: ManualTotalsOverride | None,
) -> tuple[PrintedTotals, bool]:
    """Replace printed money totals with operator-entered figures while keeping units/weight."""
    if override is None or not override.has_values():
        return printed, False
    return (
        PrintedTotals(
            merchandise_base=(
                override.merchandise_base if override.merchandise_base is not None else printed.merchandise_base
            ),
            iva=override.iva if override.iva is not None else printed.iva,
            payable=override.payable if override.payable is not None else printed.payable,
            units=printed.units,
            weight_kg=printed.weight_kg,
            additive=printed.additive,
            subtractive=override.subtractive if override.subtractive is not None else printed.subtractive,
        ),
        True,
    )


def read_printed_totals(lines: Iterable[str]) -> PrintedTotals:
    """Footer components found in the document's line text. Pages may be passed in any order."""
    texts = tuple(lines)
    additive, discount, retention = _adjustments(texts)
    rows = _tax_rows(texts)
    return PrintedTotals(
        merchandise_base=_either(_first_amount(texts, _BASE_PATTERNS), _sum_rows(rows, "base")),
        iva=_either(_iva_total(texts), _sum_rows(rows, "tax")),
        payable=_either(_first_amount(texts, _PAYABLE_PATTERNS), _sum_rows(rows, "total")),
        units=_printed_units(texts),
        weight_kg=_first_amount(texts, (_WEIGHT,)),
        additive=additive,
        subtractive=discount + retention,
        discount=discount,
        retention=retention,
    )


def line_weight_kg(line: MerchandiseLine, catalog_sack_kg: Decimal | None = None) -> Decimal | None:
    """Weight of one row in kilograms, or ``None`` when it cannot be known.

    A row counted in sacks weighs ``sacks × weight of one sack``. The sack weight is the one in the
    description (``X 40 KG``), else the catalog weight. A row counted in a mass unit weighs its
    quantity converted to kilograms.
    """
    if line.uom == "sack":
        if line.sack_weight is not None and line.sack_weight > 0:
            factor = MASS_TO_KG.get(line.sack_weight_uom or "kg")
            return None if factor is None else line.quantity * line.sack_weight * factor
        if catalog_sack_kg is not None and catalog_sack_kg > 0:
            return line.quantity * catalog_sack_kg
        return None
    factor = MASS_TO_KG.get(line.uom) if line.uom else None
    return None if factor is None else line.quantity * factor


def check_receipt_totals(  # pylint: disable=too-many-locals
    lines: Sequence[MerchandiseLine],
    printed: PrintedTotals,
    *,
    iva_rate: Decimal | None = None,
    catalog_sack_kg: Mapping[int, Decimal] | None = None,
    total_weight_kg: Decimal | None = None,
    confirmed_sack_kg: Decimal | None = None,
    manual_totals: ManualTotalsOverride | None = None,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> ReceiptCheck:
    """Check the rows against the footer. ``iva_rate`` is the tenant's configured IVA percent.

    ``total_weight_kg`` is the weight of the delivery as the user entered it. Rows with no unit are
    never assumed to be sacks. When the entered weight divided by their units is about one sack size,
    that is returned as a suggestion for the user to confirm. ``confirmed_sack_kg`` is that
    confirmation: those rows are then counted in sacks of that weight.

    - A row with no price takes it from the footer when only that row is missing (the price is
      given at the end), or is booked at 0 when the footer is already explained without it.
    - When the document prints no IVA anywhere, the tenant rate settles it: prices that include
      IVA are brought to ex-IVA, and an unprinted tax is estimated, both flagged for review.
    - A footer that was not printed cannot contradict anything, so the user is asked to review.
    """
    effective_printed, used_manual_totals = apply_manual_totals(printed, manual_totals)
    work = list(lines if confirmed_sack_kg is None else mark_as_sacks(lines, confirmed_sack_kg))
    notes: dict[int, str] = {}
    review: list[str] = []
    mismatches: list[str] = []
    if used_manual_totals:
        review.append(MANUAL_TOTALS_APPLIED)
    _settle_unpriced(work, effective_printed, notes, review, total_formula=total_formula)
    money = _check_money(work, effective_printed, iva_rate, total_formula=total_formula)
    review.extend(money.review)
    if money.mismatch:
        mismatches.append(TOTALS_NOT_RECONCILED)
    if money.inclusive and iva_rate is not None:
        _take_iva_out(work, iva_rate, notes)
    lines_units = sum((line.quantity for line in work), Decimal("0"))
    if effective_printed.units is not None and lines_units != Decimal(effective_printed.units):
        mismatches.append(UNITS_NOT_RECONCILED)
    weights = tuple(line_weight_kg(line, (catalog_sack_kg or {}).get(index)) for index, line in enumerate(work))
    total_weight = _total_weight(weights)
    _check_weight(effective_printed, total_weight, mismatches, review)
    suggestion = _read_sacks(work, total_weight_kg, review) if confirmed_sack_kg is None else None
    summary = _build_reconciliation_summary(
        work=work,
        printed=effective_printed,
        lines_units=lines_units,
        total_weight=total_weight,
        used_manual_totals=used_manual_totals,
        total_formula=total_formula,
    )
    return ReceiptCheck(
        lines=tuple(work),
        mismatches=tuple(mismatches),
        review=tuple(dict.fromkeys(review)),
        price_notes=notes,
        line_weights_kg=weights,
        total_weight_kg=total_weight,
        estimated_iva=money.estimated_iva,
        sack_suggestion=suggestion,
        reconciliation=summary,
    )


def _build_reconciliation_summary(  # pylint: disable=too-many-arguments
    *,
    work: Sequence[MerchandiseLine],
    printed: PrintedTotals,
    lines_units: Decimal,
    total_weight: Decimal | None,
    used_manual_totals: bool,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> ReconciliationSummary:
    lines_sum = _line_sum(work)
    return ReconciliationSummary(
        lines_sum=lines_sum,
        printed_base=printed.merchandise_base,
        printed_iva=printed.iva,
        printed_payable=printed.payable,
        printed_additive=printed.additive,
        printed_subtractive=printed.subtractive,
        printed_units=printed.units,
        lines_units=lines_units,
        printed_weight_kg=printed.weight_kg,
        lines_weight_kg=total_weight,
        money_delta=_money_delta(lines_sum, printed, total_formula=total_formula),
        used_manual_totals=used_manual_totals,
    )


def mark_as_sacks(lines: Sequence[MerchandiseLine], sack_kg: Decimal) -> tuple[MerchandiseLine, ...]:
    """Count the rows that show no unit in sacks of ``sack_kg``. Rows that show a unit keep it."""
    return tuple(
        replace(line, uom="sack", sack_weight=sack_kg, sack_weight_uom="kg", package_kind="sack")
        if line.uom is None
        else line
        for line in lines
    )


def _read_sacks(
    lines: Sequence[MerchandiseLine],
    total_weight_kg: Decimal | None,
    review: list[str],
) -> SackSuggestion | None:
    """Weight per unit of the rows with no unit, against the sack sizes. Suggests, never decides."""
    if total_weight_kg is None or total_weight_kg <= 0:
        return None
    unit_rows = [line for line in lines if line.uom is None]
    others = [line_weight_kg(line) for line in lines if line.uom is not None]
    if not unit_rows or any(weight is None for weight in others):
        return None
    weight = total_weight_kg - sum((w for w in others if w is not None), Decimal("0"))
    units = sum((line.quantity for line in unit_rows), Decimal("0"))
    if weight <= 0 or units <= 0:
        return None
    per_unit = weight / units
    for size in SACK_SIZES_KG:
        if abs(per_unit - size) <= size * _SACK_TOLERANCE:
            review.append(SACKS_SUGGESTED)
            return SackSuggestion(sack_weight_kg=size, units=units, weight_kg=weight)
    review.append(WEIGHT_PER_UNIT_NOT_SACK)
    return None


def _take_iva_out(work: list[MerchandiseLine], iva_rate: Decimal, notes: dict[int, str]) -> None:
    """Bring each priced row from a tax-inclusive unit price to ex-IVA."""
    for index, line in enumerate(work):
        if line.unit_cost is not None:
            net = (line.unit_cost / (Decimal("1") + iva_rate / _HUNDRED)).quantize(_UNIT_PLACES, ROUND_HALF_UP)
            work[index] = replace(line, unit_cost=net)
            notes[index] = PRICE_NOTE_IVA_REMOVED


@dataclass(frozen=True, slots=True)
class _Money:
    mismatch: bool = False
    review: tuple[str, ...] = ()
    inclusive: bool = False
    estimated_iva: Decimal | None = None


def _has_money_totals(printed: PrintedTotals) -> bool:
    return printed.merchandise_base is not None or printed.payable is not None


def _line_sum(lines: Sequence[MerchandiseLine]) -> Decimal:
    return sum((line.quantity * line.unit_cost for line in lines if line.unit_cost is not None), Decimal("0"))


def _money_delta(
    lines_sum: Decimal,
    printed: PrintedTotals,
    *,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> Decimal | None:
    """Difference between extracted lines sum and the expected base (or payable when base is absent)."""
    ref_base = _reference_base(printed, total_formula=total_formula)
    if ref_base is not None:
        return lines_sum - ref_base
    if printed.payable is not None:
        return lines_sum - (printed.payable - total_formula.net_adjustment(printed))
    return None


def _reference_base(
    printed: PrintedTotals,
    *,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> Decimal | None:
    """The merchandise base the footer implies: the printed base, else payable less tax and charges."""
    if printed.merchandise_base is not None:
        return printed.merchandise_base
    if printed.payable is not None and printed.iva is not None:
        return printed.payable - Decimal(total_formula.iva_sign) * printed.iva - total_formula.net_adjustment(printed)
    return None


def _settle_unpriced(
    work: list[MerchandiseLine],
    printed: PrintedTotals,
    notes: dict[int, str],
    review: list[str],
    *,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> None:
    """Give a row with no price one, only when the footer proves it.

    The footer base minus every priced row is what the unpriced rows cost. When that is nothing the
    rows are free (booked at 0). When exactly one row is unpriced and a positive amount remains, that
    row's price is the remainder ÷ quantity (the price is given at the end).
    """
    unpriced = [index for index, line in enumerate(work) if line.unit_cost is None]
    base = _reference_base(printed, total_formula=total_formula)
    if not unpriced or base is None:
        return
    remainder = base - _line_sum(work)
    if _whole(remainder) == 0:
        for index in unpriced:
            work[index] = replace(work[index], unit_cost=_ZERO)
            notes[index] = PRICE_NOTE_ZERO
        review.append(PRICE_ZERO_ASSUMED)
    elif len(unpriced) == 1 and remainder > 0:
        index = unpriced[0]
        cost = (remainder / work[index].quantity).quantize(_COST_PLACES, ROUND_HALF_UP)
        work[index] = replace(work[index], unit_cost=cost)
        notes[index] = PRICE_NOTE_FROM_TOTALS
        review.append(PRICE_FROM_TOTALS)


def _line_iva_sum(lines: Sequence[MerchandiseLine]) -> Decimal | None:
    """Total IVA implied by per-line ``iva_percent`` columns, or ``None`` when no row carries one."""
    has_iva = any(line.iva_percent is not None for line in lines)
    if not has_iva:
        return None
    return sum(
        (
            line.quantity * line.unit_cost * ((line.iva_percent or _ZERO) / _HUNDRED)
            for line in lines
            if line.unit_cost is not None
        ),
        _ZERO,
    )


def _check_money(
    lines: Sequence[MerchandiseLine],
    printed: PrintedTotals,
    iva_rate: Decimal | None,
    *,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> _Money:
    """Rows against the printed base and payable. Returns what to report, not what to do."""
    unpriced = any(line.unit_cost is None for line in lines)
    if not _has_money_totals(printed):
        return _Money(review=(TOTALS_NOT_PRINTED, UNPRICED_LINES) if unpriced else (TOTALS_NOT_PRINTED,))
    if unpriced:
        return _Money(mismatch=True)
    rate = iva_rate if iva_rate is not None and iva_rate > 0 else None
    line_sum = _line_sum(lines)
    base = printed.merchandise_base
    inclusive = False
    if base is not None and _whole(line_sum) != _whole(base):
        # No IVA printed anywhere, but the rows add up to the base once the tenant rate is taken out.
        inclusive = (
            printed.iva is None and rate is not None and _whole(line_sum / (1 + rate / _HUNDRED)) == _whole(base)
        )
        if not inclusive:
            return _Money(mismatch=True)
    basis = base if base is not None else line_sum
    if printed.payable is None:
        return _money_without_payable(inclusive, line_sum, base)
    return _money_against_payable(
        printed,
        basis,
        rate,
        base_printed=base is not None,
        inclusive=inclusive,
        lines_iva=_line_iva_sum(lines),
        total_formula=total_formula,
    )


def _money_without_payable(inclusive: bool, line_sum: Decimal, base: Decimal | None) -> _Money:
    if inclusive and base is not None:
        return _Money(review=(IVA_ESTIMATED,), inclusive=True, estimated_iva=line_sum - base)
    return _Money()


def _money_against_payable(  # pylint: disable=too-many-arguments
    printed: PrintedTotals,
    basis: Decimal,
    rate: Decimal | None,
    *,
    base_printed: bool,
    inclusive: bool,
    lines_iva: Decimal | None = None,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> _Money:
    payable = printed.payable
    if payable is None:
        return _Money(inclusive=inclusive)
    adjustment = total_formula.net_adjustment(printed)
    iva_sign = Decimal(total_formula.iva_sign)
    if printed.iva is not None:
        explained = _whole(basis + iva_sign * printed.iva + adjustment) == _whole(payable)
        return _Money(mismatch=not explained, inclusive=inclusive)
    if (not inclusive and _whole(basis + adjustment) == _whole(payable)) or (
        lines_iva is not None and _whole(basis + iva_sign * lines_iva + adjustment) == _whole(payable)
    ):
        return _Money(inclusive=inclusive)
    if (
        rate is not None
        and total_formula.iva_sign != 0
        and _whole(basis + iva_sign * (basis * rate / _HUNDRED) + adjustment) == _whole(payable)
    ):
        return _Money(review=(IVA_ESTIMATED,), inclusive=inclusive, estimated_iva=basis * rate / _HUNDRED)
    if base_printed:
        # The rows explain the printed base. The payable differs by a tax the document did not print.
        return _Money(review=(IVA_NOT_CONFIRMED,), inclusive=inclusive)
    return _Money(mismatch=True)


def _total_weight(weights: Sequence[Decimal | None]) -> Decimal | None:
    """Sum of the row weights, only when every row has one."""
    known = [weight for weight in weights if weight is not None]
    if not known or len(known) != len(weights):
        return None
    return sum(known, Decimal("0"))


def _check_weight(
    printed: PrintedTotals,
    total_weight: Decimal | None,
    mismatches: list[str],
    review: list[str],
) -> None:
    if printed.weight_kg is None:
        return
    if total_weight is None:
        review.append(WEIGHT_NOT_VERIFIED)
    elif abs(total_weight - printed.weight_kg) > _WEIGHT_TOLERANCE_KG:
        mismatches.append(WEIGHT_NOT_RECONCILED)


def _whole(value: Decimal) -> Decimal:
    """Integer normalization for COP (DEC-RI-8): round half up to whole pesos, then compare exactly."""
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _first_amount(texts: Sequence[str], patterns: tuple[re.Pattern[str], ...]) -> Decimal | None:
    for pattern in patterns:
        for text in texts:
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
    if by_rate:
        return sum(by_rate.values(), Decimal("0"))
    return _first_amount(texts, (_IVA_STANDALONE,))


@dataclass(frozen=True, slots=True)
class _TaxRow:
    base: Decimal
    tax: Decimal
    total: Decimal | None


def _tax_rows(texts: Sequence[str]) -> tuple[_TaxRow, ...]:
    """Rows of a printed tax summary. A row counts only when its rate explains its tax.

    ``IVA : 19.00% 420.17 79.83`` and ``19 53.884 10.238 64.122`` are read this way. A row of a
    table whose figures do not follow from the rate (a column of unrelated numbers) is ignored.
    """
    found: dict[tuple[Decimal, Decimal, Decimal], _TaxRow] = {}
    for text in texts:
        for match in _IVA_BASE_TAX.finditer(text):
            row = _tax_row(match, with_total=False)
            if row is not None:
                found.setdefault((Decimal(match.group("rate").replace(",", ".")), row.base, row.tax), row)
        table = _TAX_TABLE_ROW.match(text)
        if table is not None:
            row = _tax_row(table, with_total=True)
            if row is not None:
                found.setdefault((Decimal(table.group("rate")), row.base, row.tax), row)
    return tuple(found.values())


def _tax_row(match: re.Match[str], *, with_total: bool) -> _TaxRow | None:
    rate = Decimal(match.group("rate").replace(",", "."))
    base = parse_printed_amount(match.group("base"))
    tax = parse_printed_amount(match.group("tax"))
    total = parse_printed_amount(match.group("total")) if with_total else None
    if base is None or tax is None or (with_total and total is None):
        return None
    if with_total:
        if rate not in _KNOWN_TAX_TABLE_RATES:
            return None
        has_trailing = bool((match.groupdict().get("trailing") or "").strip())
        if has_trailing and base < _TAX_TRAILING_MIN_BASE and tax == 0:
            return None
    if abs(base * rate / _HUNDRED - tax) > _TAX_ROW_TOLERANCE:
        return None
    if total is not None and abs(base + tax - total) > _TAX_ROW_TOLERANCE:
        return None
    return _TaxRow(base=base, tax=tax, total=total)


def _either(printed: Decimal | None, fallback: Decimal | None) -> Decimal | None:
    """The amount printed under its own label, else the one a tax summary implies."""
    return printed if printed is not None else fallback


def _sum_rows(rows: Sequence[_TaxRow], field_name: str) -> Decimal | None:
    """The sum of one column over the tax rows, or ``None`` when no row prints it."""
    values = [getattr(row, field_name) for row in rows if getattr(row, field_name) is not None]
    return sum(values, Decimal("0")) if values else None


def _printed_units(texts: Sequence[str]) -> int | None:
    for text in texts:
        match = _UNITS.search(text)
        if match is not None:
            return int(match.group("units"))
    return None


def _adjustments(texts: Sequence[str]) -> tuple[Decimal, Decimal, Decimal]:
    """Freight/charges (added), discounts, and retentions, each printed value once per kind."""
    additive = Decimal("0")
    discount = Decimal("0")
    retention = Decimal("0")
    seen: set[tuple[str, Decimal]] = set()
    for text in texts:
        for kind, pattern in (("add", _ADDITIVE), ("disc", _DISCOUNT), ("ret", _RETENTION)):
            for match in pattern.finditer(text):
                value = parse_printed_amount(match.group("amount"))
                if value is None or (kind, value) in seen:
                    continue
                seen.add((kind, value))
                if kind == "add":
                    additive += value
                elif kind == "disc":
                    discount += value
                else:
                    retention += value
    return additive, discount, retention
