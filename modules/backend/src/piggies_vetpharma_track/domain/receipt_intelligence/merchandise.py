"""Flexible merchandise lines from extracted invoice text.

A product is one of two shapes:

- Ivanagro: a ``CANT:`` quantity. The name may sit on that row or on the rows
  above it, including a short wrap such as ``Dos``. The unit and line amounts
  sit on that row, on the code row below it, or on the code row above it.
- Bioaditivos: one row that starts with an item index, a name, a quantity, and
  a unit amount.

Lot and expiry tokens stay out of the description. A line with no quantity is
not merchandise. A line with no reconcilable unit price stays unpriced.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

_CANT = re.compile(r"\bCANT\s*:\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)
_EXPEDITION = re.compile(r"Expedici[oó]n\s+(\d{1,2})[/-](\d{1,2})[/-](\d{4})", re.IGNORECASE)
_CREATION = re.compile(r"(\d{4})-(\d{2})-(\d{2})\s*Fecha y hora de creaci[oó]n", re.IGNORECASE)
_INVOICE_STAMP = re.compile(r"Fecha y hora Factura\s+(\d{1,2})[/-](\d{1,2})[/-](\d{4})", re.IGNORECASE)
_BIO_LINE = re.compile(
    r"^\d+\s+(?P<name>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ].{2,}?)\s+"
    r"(?P<qty>\d+[.,]\d{2})\s+(?P<unit>\d{1,3}(?:[.,]\d{3})*[.,]\d{2})\b"
)
_FRAGMENT = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{1,12}$")
_RATE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_PERCENT = re.compile(r"\d+(?:[.,]\d+)?\s*%")
_LOTE = re.compile(r"\bLOTE\s*:\s*\S+", re.IGNORECASE)
_VENC = re.compile(r"\bVENC\s*:\s*\S+", re.IGNORECASE)
_AMOUNT = re.compile(r"\d[\d.,]*")
_DATE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_CODE_LINE = re.compile(r"^\d+\s+\d{6,}\b")
_LETTERS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")


@dataclass(frozen=True, slots=True)
class MerchandiseLine:
    """One bought row. ``unit_cost`` is unset when the amounts do not reconcile."""

    page_number: int
    line_index: int
    raw_text: str
    description: str
    quantity: Decimal
    unit_cost: Decimal | None


@dataclass(frozen=True, slots=True)
class SupplierItemCandidate:
    """Active supplier item the matcher may bind to a description."""

    item_id: UUID
    name: str
    base_uom: str


def parse_invoice_date(lines: tuple[str, ...]) -> date | None:
    """Invoice issue date. Due dates and the order's saved timestamp are not this date."""
    text = "\n".join(lines)
    expedition = _EXPEDITION.search(text)
    if expedition is not None:
        return _calendar(int(expedition.group(3)), int(expedition.group(2)), int(expedition.group(1)))
    creation = _CREATION.search(text)
    if creation is not None:
        return _calendar(int(creation.group(1)), int(creation.group(2)), int(creation.group(3)))
    stamp = _INVOICE_STAMP.search(text)
    if stamp is not None:
        return _calendar(int(stamp.group(3)), int(stamp.group(2)), int(stamp.group(1)))
    return None


def _calendar(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_merchandise(
    lines: tuple[tuple[int, int, str], ...] | list[tuple[int, int, str]],
    *,
    tax_rates: tuple[Decimal, ...] = (),
) -> tuple[MerchandiseLine, ...]:
    """Return merchandise rows in document order. Headers and totals are ignored."""
    rows = tuple(lines)
    parsed: list[MerchandiseLine] = []
    for index, (page_number, line_index, raw_text) in enumerate(rows):
        bio = _BIO_LINE.match(raw_text.strip())
        if bio is not None:
            quantity = _parse_amount(bio.group("qty"))
            unit_cost = _parse_amount(bio.group("unit"))
            description = _clean_name(bio.group("name"))
            if quantity is not None and quantity > 0 and description:
                parsed.append(
                    MerchandiseLine(
                        page_number=page_number,
                        line_index=line_index,
                        raw_text=raw_text.strip(),
                        description=description,
                        quantity=quantity,
                        unit_cost=unit_cost,
                    )
                )
            continue
        cant = _CANT.search(raw_text)
        if cant is None:
            continue
        quantity = _parse_amount(cant.group(1))
        description = _description(rows, index, raw_text)
        if quantity is None or quantity <= 0 or not description:
            continue
        parsed.append(
            MerchandiseLine(
                page_number=page_number,
                line_index=line_index,
                raw_text=raw_text.strip(),
                description=description,
                quantity=quantity,
                unit_cost=_unit_cost_near(rows, index, raw_text, quantity, tax_rates),
            )
        )
    return tuple(parsed)


def match_supplier_item(
    description: str,
    candidates: tuple[SupplierItemCandidate, ...] | list[SupplierItemCandidate],
) -> SupplierItemCandidate | None:
    """Bind a description to one supplier item. Ambiguous ties stay unmatched."""
    folded = _fold(description)
    if len(folded) < 4:
        return None
    hits = [item for item in candidates if _names_align(folded, _fold(item.name))]
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]
    ranked = sorted(hits, key=lambda item: len(_fold(item.name)), reverse=True)
    if len(_fold(ranked[0].name)) > len(_fold(ranked[1].name)):
        return ranked[0]
    return None


def _description(
    rows: tuple[tuple[int, int, str], ...],
    index: int,
    raw_text: str,
) -> str:
    """Name cluster above ``CANT``, plus a name that shares the ``CANT`` row."""
    above = _description_before(rows, index)
    own = _description_on_line(raw_text)
    if above and own:
        return _clean_name(f"{above} {own}")
    return own or above


def _description_on_line(raw_text: str) -> str:
    """Name and ``CANT`` sometimes share one row. The name is the text before the lot."""
    match = re.match(r"^(?P<name>.+?)\s+\b(?:LOTE|CANT|VENC)\b", raw_text.strip(), re.IGNORECASE)
    if match is None:
        return ""
    name = _clean_name(match.group("name"))
    if not _is_name(name):
        return ""
    return name


def _unit_cost_near(
    rows: tuple[tuple[int, int, str], ...],
    index: int,
    raw_text: str,
    quantity: Decimal,
    extra_rates: tuple[Decimal, ...] = (),
) -> Decimal | None:
    """Try the code row below, the code row above, then the ``CANT`` row itself."""
    candidates: list[str] = []
    if index + 1 < len(rows) and _CODE_LINE.match(rows[index + 1][2].strip()):
        candidates.append(rows[index + 1][2])
    if index and _CODE_LINE.match(rows[index - 1][2].strip()):
        candidates.append(f"{rows[index - 1][2]} {raw_text}")
    candidates.append(raw_text)
    for text in candidates:
        cost = _unit_cost(quantity, text, extra_rates)
        if cost is not None:
            return cost
    return None


def _unit_cost(
    quantity: Decimal,
    raw_text: str,
    extra_rates: tuple[Decimal, ...] = (),
) -> Decimal | None:
    """Last amount pair where the line total matches the unit price, with or without IVA."""
    amounts = _money_amounts(raw_text)
    printed = tuple(_parse_amount(token) or Decimal("0") for token in _RATE.findall(raw_text))
    rates = printed + extra_rates
    for unit, total in zip(reversed(amounts[:-1]), reversed(amounts[1:]), strict=False):
        if unit <= 0 or total <= 0:
            continue
        expected = unit * quantity
        if _close(expected, total):
            return unit
        for rate in rates:
            if rate <= 0 or rate > 100:
                continue
            with_tax = expected * (1 + rate / Decimal("100"))
            if _close(with_tax, total):
                return unit
    return None


def _close(expected: Decimal, actual: Decimal) -> bool:
    return abs(expected - actual) <= max(Decimal("1"), expected.copy_abs() * Decimal("0.01"))


def _money_amounts(raw_text: str) -> list[Decimal]:
    cleaned = _PERCENT.sub(" ", raw_text)
    cleaned = _LOTE.sub(" ", cleaned)
    cleaned = _VENC.sub(" ", cleaned)
    cleaned = _CANT.sub(" ", cleaned)
    amounts: list[Decimal] = []
    for token in _AMOUNT.findall(cleaned):
        digits = re.sub(r"\D", "", token)
        if len(digits) >= 8:
            continue
        parsed = _parse_amount(token)
        if parsed is not None:
            amounts.append(parsed)
    return amounts


def _parse_amount(token: str) -> Decimal | None:  # pylint: disable=too-many-return-statements
    """Accept thousand-dot, thousand-comma, and two-decimal amounts."""
    text = token.strip()
    if not re.fullmatch(r"\d[\d.,]*", text):
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            return Decimal(text.replace(".", "").replace(",", "."))
        return Decimal(text.replace(",", ""))
    if "," in text:
        tail = text.rsplit(",", 1)[1]
        if len(tail) == 3 and all(len(part) == 3 for part in text.split(",")[1:]):
            return Decimal(text.replace(",", ""))
        return Decimal(text.replace(",", "."))
    if "." in text:
        parts = text.split(".")
        if all(len(part) == 3 for part in parts[1:]):
            return Decimal(text.replace(".", ""))
        if len(parts[-1]) <= 2:
            return Decimal(text)
    return Decimal(text)


def _description_before(
    rows: tuple[tuple[int, int, str], ...],
    index: int,
) -> str:
    """Contiguous name rows above ``CANT``. A wrap such as ``Dos`` stays with the name."""
    parts: list[str] = []
    for cursor in range(index - 1, -1, -1):
        text = rows[cursor][2].strip()
        if _CANT.search(text):
            break
        if _is_name(text) or _FRAGMENT.fullmatch(text):
            parts.append(text)
            continue
        if parts:
            break
        if _is_skippable(text) or _CODE_LINE.match(text):
            continue
        break
    if not parts:
        return ""
    parts.reverse()
    return _clean_name(" ".join(parts))


def _is_name(text: str) -> bool:
    if _is_skippable(text) or _CODE_LINE.match(text) or _CANT.search(text):
        return False
    if len(text) > 120:
        return False
    return len(_LETTERS.findall(text)) >= 4


def _is_skippable(text: str) -> bool:
    folded = _fold(text)
    if not text or _DATE.match(text):
        return True
    markers = ("CUFE", "NIT", "PAGINA", "SON:", "NUMERO TOTAL", "FACTURA", "RANGO AUTORIZADO")
    return any(marker in folded for marker in markers)


def _clean_name(text: str) -> str:
    without_lot = _LOTE.sub(" ", text)
    without_expiry = _VENC.sub(" ", without_lot)
    return re.sub(r"\s+", " ", without_expiry).strip(" -")


def _names_align(description: str, item_name: str) -> bool:
    if len(item_name) < 4:
        return False
    return item_name in description or description in item_name


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.upper())
    letters = "".join(character for character in decomposed if not unicodedata.combining(character))
    return re.sub(r"[^A-Z0-9]+", " ", letters).strip()
