# pylint: disable=too-many-lines
"""Flexible merchandise lines from extracted invoice text.

A product is one of these shapes:

- Ivanagro: a ``CANT:`` quantity. The name may sit on that row or on the rows
  above it, including a short wrap such as ``Dos``. The unit and line amounts
  sit on that row, on the code row below it, or on the code row above it.
- Bioaditivos: one row that starts with an item index, a name, a quantity, and
  a unit amount — or a split shape where name/unit/total sit on one row and
  ``2.00 …`` quantity leads the next row.
- Tabular (for example Colanta, Agralba, Amerivet): one row with an item index,
  optional codes, a name, then numeric columns (``$`` money, mid-row UoM, and
  ``%`` tokens allowed). Quantity and unit price are the one pair whose product
  reconciles with a trailing amount, with tax, line discount, or percent
  discount. Ambiguous multi-pair rows are skipped. This shape is only read when
  the document has no ``CANT:`` rows.
- Alpha SKU-first (for example AgroPic): ``IAA38 NAME UND 50 … $1,646 … $82,300``.
- Dense SKU-first OCR (common on Colombian electronic invoices): a hyphenated
  supplier code, then numeric columns, then the product name/unit. Same
  quantity×unit reconciliation as tabular rows.

- The Factory HKA (Tierragro / Pérez y Cardona): ``# CODE QTY 94 NAME unit IVA rate tax [disc] total``.
  The code is the supplier's own code. The total includes the row's tax.
- Total before unit (Nutrifarm): ``# NAME qty total unit tax``. The pair is the one whose product is the total.
- Dense SKU rows (Ivanagro medicines) print the unit rounded to whole pesos, so the unit is the row total
  divided by the quantity.

Lot and expiry tokens stay out of the description. A line with no quantity is
not merchandise. A line with no reconcilable unit price stays unpriced.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple
from uuid import UUID

from rapidfuzz import fuzz

from piggies_vetpharma_track.domain.receipt_intelligence.boilerplate import (
    has_product_signal,
    is_receipt_boilerplate_line,
)
from piggies_vetpharma_track.domain.receipt_intelligence.feed_presentation import (
    parse_feed_presentation,
)

_CANT = re.compile(r"\bCANT\s*:\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)
_EXPEDITION = re.compile(r"Expedici[oó]n\s+(\d{1,2})[/-](\d{1,2})[/-](\d{4})", re.IGNORECASE)
_CREATION = re.compile(r"(\d{4})-(\d{2})-(\d{2})\s*Fecha y hora de creaci[oó]n", re.IGNORECASE)
# Ivanagro: label on its own line ("Fecha y Hora de la Creación:") then DMY below.
_CREATION_LABEL = re.compile(
    r"Fecha\s+y\s+Hora\s+de\s+(?:la\s+)?[Cc]reaci[oó]n\s*:?",
    re.IGNORECASE,
)
_INVOICE_STAMP = re.compile(r"Fecha y hora Factura\s+(\d{1,2})[/-](\d{1,2})[/-](\d{4})", re.IGNORECASE)
_INVOICE_STAMP_LABEL = re.compile(r"Fecha\s+y\s+hora\s+Factura\s*:?\s*$", re.IGNORECASE)
_FECHA_FACTURA_HEADER = re.compile(r"\bFECHA\s+FACTURA\b", re.IGNORECASE)
_PRINT_STAMP = re.compile(
    r"Fecha\s*[-–]?\s*Hora\s+de\s+Impresi[oó]n\s*:?\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})",
    re.IGNORECASE,
)
_EXPEDITION_ISO = re.compile(r"Expedici[oó]n\s*:?\s*(\d{4})-(\d{2})-(\d{2})", re.IGNORECASE)
_EXPEDITION_HEADER = re.compile(r"\bExpedici[oó]n\b", re.IGNORECASE)
# Agralba / Amerivet / AgroPic issue-date labels (not vencimiento).
_FECHA_EXPEDICION_LABEL = re.compile(
    r"Fecha\s+Expedici[oó]n\s*:\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})",
    re.IGNORECASE,
)
_FECHA_EMISION = re.compile(
    r"Fecha\s+de\s+emisi[oó]n\s*:\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})",
    re.IGNORECASE,
)
_FECHA_DIAN = re.compile(r"Fecha\s+DIAN\s*:\s*(\d{4})-(\d{2})-(\d{2})", re.IGNORECASE)
# DIAN validation stamp (``Fecha Validación DIAN: 2026-02-23 10:07:40``). Checked last, after the issue labels.
_FECHA_VALIDACION_DIAN = re.compile(r"Fecha\s+Validaci[oó]n\s+DIAN\s*:\s*(\d{4})-(\d{2})-(\d{2})", re.IGNORECASE)
# Issue date printed as ``FECHA DE GENERACIÓN:`` (same line) or ``RUTA FECHA GENERACIÓN`` (date below).
# ``Fecha y Hora de Generación: 2026-02-13 13:53:06`` (The Factory HKA) is the same stamp.
_FECHA_GENERACION_LABEL = re.compile(
    r"FECHA\s+(?:DE\s+|Y\s+HORA\s+DE\s+)?GENERACI[oÓó]N\s*:?",
    re.IGNORECASE,
)
# ``Fecha: 2025-12-26 hasta 2026-12-26`` is the validity of the numbering resolution, not the issue date.
_FECHA_COLON_YMD = re.compile(
    r"\bFECHA\s*:\s*(\d{4})[/-](\d{2})[/-](\d{1,2})\b(?!\s*(?:hasta|al)\b)",
    re.IGNORECASE,
)
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY_DATE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
_SPACED_YMD = re.compile(r"\b(\d{4})\s+(\d{2})\s+(\d{2})\b")
_PRICE_ROW_LEAD = re.compile(r"^(?:PI|UM|UND)\b", re.IGNORECASE)
_ROW_INDEX = re.compile(r"^(?P<index>\d{1,4})\s+(?P<rest>.+)$")
_NUMBER_TOKEN = re.compile(r"\d[\d.,]*")
_MAX_QUANTITY = Decimal("100000")
_BIO_LINE = re.compile(
    r"^\d+\s+(?P<name>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ].{2,}?)\s+"
    r"(?P<qty>\d+[.,]\d{2})\s+(?P<unit>\d{1,3}(?:[.,]\d{3})*[.,]\d{2})\b"
)
# Bioaditivos v2: name + unit + total on one row; quantity leads the next row.
_BIO_NAME_PRICE = re.compile(
    r"^(?P<name>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ].+?)\s+"
    r"(?P<unit>\d{1,3}(?:[.,]\d{3})*[.,]\d{2})\s+"
    r"(?:[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,16}\s+)?"
    r"(?P<total>\d{1,3}(?:[.,]\d{3})*[.,]\d{2})\s*$"
)
_BIO_QTY_NEXT = re.compile(r"^(?P<qty>\d+[.,]\d{2})\b")
_FRAGMENT = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{1,12}$")
_RATE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_PERCENT = re.compile(r"\d+(?:[.,]\d+)?\s*%")
_LOTE = re.compile(r"\bLOTE\s*:\s*\S+", re.IGNORECASE)
_VENC = re.compile(r"\bVENC\s*:\s*\S+", re.IGNORECASE)
_AMOUNT = re.compile(r"\d[\d.,]*")
_DATE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_CODE_LINE = re.compile(r"^\d+\s+\d{6,}\b")
_DENSE_SKU_LEAD = re.compile(r"^(?P<sku>\d{1,3}(?:-\d{1,3}){2,}-\d+)\s+(?P<rest>.+)$")
# The Factory HKA row: ``4 118614 1.00 94 NAME 420.17 IVA 19.00 79.83 [discount] 500.00``.
_FACTORY_HKA_ROW = re.compile(
    r"^(?P<index>\d{1,3})\s+(?P<sku>[A-Za-z0-9][A-Za-z0-9-]{1,19})\s+(?P<qty>\d[\d.,]*)\s+(?P<dian>\d{1,3})\s+"
    r"(?P<name>.+?)\s+(?P<unit>\d[\d.,]*)\s+(?P<tax>[A-Za-z]{2,4})\s+(?P<rate>\d[\d.,]*)\s+"
    r"(?P<tax_amount>\d[\d.,]*)(?:\s+(?P<discount>\d[\d.,]*))?\s+(?P<total>\d[\d.,]*)$"
)
_EXACT_UNIT_PLACES = Decimal("0.000001")
_HALF_PESO = Decimal("0.5")
# AgroPic / SIESA: alphanumeric supplier code then description + qty/money columns.
_ALPHA_SKU_LEAD = re.compile(
    r"^(?P<sku>[A-Za-z]{1,8}\d{1,8}[A-Za-z0-9]*)\s+(?P<rest>.+)$",
)
_LETTERS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
_CURRENCY_AMOUNT = re.compile(r"^\$?\s*(?P<amount>\d[\d.,]*)$")
# Bracketed supplier SKU rows (Colombian feed invoices). Optional leading reference
# (``031557``) and row index (``1.``) come before the ``[SKU]`` token.
_BRACKET_SKU_LEAD = re.compile(
    r"^(?:\d{5,}\s+)?(?:\d{1,4}\.?\s+)?\[(?P<sku>[A-Za-z0-9]{3,12})\]\s+(?P<rest>.+)$",
)
_PERCENT_TOKEN = re.compile(r"^\d{1,2}(?:[.,]\d+)?%$")
# A column that is a percent on its own (``19%``, ``0,00%``). It is read as an IVA or discount column, never an amount.
_PERCENT_VALUE = re.compile(r"^(?P<value>\d{1,3}(?:[.,]\d+)?)%$")
# A percent line discount above this is not read as one (the ceiling of ``_MAX_LINE_DISCOUNT``).
_MAX_PERCENT_DISCOUNT = Decimal("50")
# Relative tolerance for a row that reconciles only with a percent discount (the loose 1% check is not used there).
_TAX_TOLERANCE = Decimal("0.001")
_HUNDRED = Decimal("100")
_UNIT_PERCENT_PLACES = Decimal("0.01")
# VAT rate printed right before its IVA column (``5% IVA``). ICA is a municipal tax, not VAT,
# so it never sets an IVA rate, though its label is still skipped while walking the columns.
_INLINE_RATE_BEFORE_TAX = re.compile(r"(?P<rate>\d{1,2}(?:[.,]\d+)?)\s*%\s*IVA\b", re.IGNORECASE)
_TAX_LABELS = frozenset({"IVA", "ICA"})
# Product-line words that can trail the numeric columns (a wrapped name). They stay in the
# description. They are skipped only so the column walk can reach the numbers.
_TRAILING_NAME_WORDS = frozenset({"PDO", "PLUS", "ESPECIAL", "ESP", "MDO"})
# A column header that OCR glued onto the end of a product row. It is dropped, not kept as name text.
_GLUED_HEADER_WORDS = frozenset({"UNITARIO"})
_INLINE_UOM_MAP: dict[str, str] = {
    "BTO": "sack",
    "BTOS": "sack",
    "BULTO": "sack",
    "BULTOS": "sack",
    "SACO": "sack",
    "SACOS": "sack",
    "SACK": "sack",
    "SACKS": "sack",
    "BAG": "sack",
    "BAGS": "sack",
    "KG": "kg",
    "KGS": "kg",
    "KILO": "kg",
    "KILOS": "kg",
    "G": "g",
    "GR": "g",
    "LB": "lb",
    "LBS": "lb",
    "TON": "ton",
    "TONS": "ton",
    "TONELADA": "ton",
    "TONELADAS": "ton",
    "TM": "ton",
    "MT": "ton",
    "L": "L",
    "LT": "L",
    "LTS": "L",
    "M3": "m3",
    "SOB": "ea",
    "SOBRE": "ea",
    "SOBRES": "ea",
    "ML": "ml",
}
# Column UoM only — not pack-size crumbs inside names (``X 25 KG``, ``100 ML``).
# Bulk feed columns use TON/TM (and rarely M3); keep KG/ML out so ``X 40 KG`` stays in the name.
_COLUMN_UOM_TOKENS = frozenset(
    {
        "UN",
        "UND",
        "UNID",
        "UNIDAD",
        "EA",
        "FCO",
        "BLLA",
        "CAJA",
        "SOB",
        "SOBRE",
        "SOBRES",
        "BTO",
        "BTOS",
        "BULTO",
        "BULTOS",
        "SACO",
        "SACOS",
        "LT",  # Agralba liquid column (distinct from ``ML`` pack size in the name)
        "TON",
        "TONS",
        "TONELADA",
        "TONELADAS",
        "TM",
        "MT",
        "M3",
    }
)
# IVA % values commonly printed as their own column on Colombian invoices.
_COMMON_TAX_RATES = frozenset({Decimal("5"), Decimal("19")})
_HEADER_WORDS = frozenset(
    {
        "BRUTO",
        "CANT",
        "CANTIDAD",
        "COD",
        "CODIGO",
        "DESC",
        "DESCRIPCION",
        "DESCUENTO",
        "DTO",
        "ITEM",
        "ITEMS",
        "IVA",
        "LOTE",
        "NETO",
        "P",  # short column glyph on some DIAN layouts ("DESC % P CERO")
        "PCT",
        "PORC",
        "PRECIO",
        "PRODUCTO",
        "REF",
        "REFERENCIA",
        "TOTAL",
        "UM",
        "UN",
        "UND",
        "UNIDAD",
        "UNIT",
        "UNITARIO",
        "VALOR",
        "VENC",
        "VENCIMIENTO",
        "CERO",  # "P CERO" / zero-rate IVA column
    }
)
_MIN_HEADER_STRIP = 2
_MAX_LINE_DISCOUNT = Decimal("0.5")


@dataclass(frozen=True, slots=True)
class MerchandiseLine:  # pylint: disable=too-many-instance-attributes
    """One bought row. ``unit_cost`` is unset when the amounts do not reconcile."""

    page_number: int
    line_index: int
    raw_text: str
    description: str
    quantity: Decimal
    unit_cost: Decimal | None
    uom: str | None = None
    sack_weight: Decimal | None = None
    sack_weight_uom: str | None = None
    package_kind: str | None = None
    feed_signal: bool = False
    # Feed stage vocabulary (e.g. ``prebaiting``, ``nursery``). Routing matches it to tenant barn stages.
    production_stage: str | None = None
    # The supplier's own code, printed in brackets before the name (``[031557]``). Matches an item's supplier SKU.
    supplier_sku: str | None = None
    # Tax and discount columns read from the row. ``unit_cost`` is already net of ``discount_percent`` and ex-IVA.
    discount_percent: Decimal | None = None
    iva_percent: Decimal | None = None
    # The printed line total the row reconciles with: quantity × net unit × (1 + IVA).
    line_total: Decimal | None = None


@dataclass(frozen=True, slots=True)
class SupplierItemCandidate:  # pylint: disable=too-many-instance-attributes
    """Active supplier item the matcher may bind to a description."""

    item_id: UUID
    name: str
    base_uom: str
    item_class: str = "supply"
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    reference_product_id: UUID | None = None
    supplier_sku: str | None = None
    iva_percent: Decimal | None = None


def parse_invoice_date(lines: tuple[str, ...]) -> date | None:  # pylint: disable=too-many-return-statements
    """Invoice issue date. Due dates and the order's saved timestamp are not this date."""
    text = "\n".join(lines)
    expedition = _EXPEDITION.search(text)
    if expedition is not None:
        return _calendar(int(expedition.group(3)), int(expedition.group(2)), int(expedition.group(1)))
    creation = _CREATION.search(text)
    if creation is not None:
        return _calendar(int(creation.group(1)), int(creation.group(2)), int(creation.group(3)))
    stamped = _creation_label_date(lines)
    if stamped is not None:
        return stamped
    stamp = _INVOICE_STAMP.search(text)
    if stamp is not None:
        return _calendar(int(stamp.group(3)), int(stamp.group(2)), int(stamp.group(1)))
    invoice_block = _label_then_date(lines, _INVOICE_STAMP_LABEL)
    if invoice_block is not None:
        return invoice_block
    fecha_factura = _fecha_factura_column(lines)
    if fecha_factura is not None:
        return fecha_factura
    iso = _EXPEDITION_ISO.search(text)
    if iso is not None:
        return _calendar(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
    column = _expedition_column(lines)
    if column is not None:
        return column
    # Explicit issue labels that already worked keep precedence. The generation stamp and the
    # DIAN validation stamp only fill in when those labels are absent.
    labeled = _fecha_issue_label_date(text)
    if labeled is not None:
        return labeled
    generated = _generacion_date(lines)
    if generated is not None:
        return generated
    validated = _FECHA_VALIDACION_DIAN.search(text)
    if validated is not None:
        return _calendar(int(validated.group(1)), int(validated.group(2)), int(validated.group(3)))
    printed = _PRINT_STAMP.search(text)
    if printed is not None:
        return _calendar(int(printed.group(3)), int(printed.group(2)), int(printed.group(1)))
    return None


def _fecha_issue_label_date(text: str) -> date | None:
    """Agralba / Amerivet / AgroPic issue stamps (not vencimiento)."""
    labeled = _FECHA_EXPEDICION_LABEL.search(text)
    if labeled is not None:
        return _calendar(int(labeled.group(3)), int(labeled.group(2)), int(labeled.group(1)))
    emision = _FECHA_EMISION.search(text)
    if emision is not None:
        return _calendar(int(emision.group(3)), int(emision.group(2)), int(emision.group(1)))
    dian = _FECHA_DIAN.search(text)
    if dian is not None:
        return _calendar(int(dian.group(1)), int(dian.group(2)), int(dian.group(3)))
    fecha_colon = _FECHA_COLON_YMD.search(text)
    if fecha_colon is not None:
        return _calendar(int(fecha_colon.group(1)), int(fecha_colon.group(2)), int(fecha_colon.group(3)))
    return None


def _creation_label_date(lines: tuple[str, ...]) -> date | None:
    """``Fecha y Hora de la Creación:`` with the calendar day on the same or next line."""
    for index, line in enumerate(lines):
        match = _CREATION_LABEL.search(line)
        if match is None:
            continue
        same = _first_calendar_date(line[match.end() :])
        if same is not None:
            return same
        if index + 1 < len(lines):
            below = _first_calendar_date(lines[index + 1])
            if below is not None:
                return below
    return None


def _generacion_date(lines: tuple[str, ...]) -> date | None:
    """Issue date after ``FECHA DE GENERACIÓN`` / ``FECHA GENERACIÓN``: same line first, else the line below."""
    for index, line in enumerate(lines):
        match = _FECHA_GENERACION_LABEL.search(line)
        if match is None:
            continue
        same = _first_calendar_date(line[match.end() :])
        if same is not None:
            return same
        if index + 1 < len(lines):
            below = _first_calendar_date(lines[index + 1])
            if below is not None:
                return below
    return None


def _fecha_factura_column(lines: tuple[str, ...]) -> date | None:
    """``… FECHA FACTURA`` header with ``2026 06 23`` (or ISO/DMY) on the row below."""
    for index, line in enumerate(lines[:-1]):
        if not _FECHA_FACTURA_HEADER.search(line):
            continue
        below = lines[index + 1]
        spaced = _SPACED_YMD.search(below)
        if spaced is not None:
            return _calendar(int(spaced.group(1)), int(spaced.group(2)), int(spaced.group(3)))
        found = _first_calendar_date(below)
        if found is not None:
            return found
    return None


def _label_then_date(lines: tuple[str, ...], label: re.Pattern[str]) -> date | None:
    for index, line in enumerate(lines[:-1]):
        if label.search(line) is None:
            continue
        found = _first_calendar_date(lines[index + 1])
        if found is not None:
            return found
    return None


def _first_calendar_date(text: str) -> date | None:
    iso = _ISO_DATE.search(text)
    if iso is not None:
        return _calendar(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
    dmy = _DMY_DATE.search(text)
    if dmy is not None:
        return _calendar(int(dmy.group(3)), int(dmy.group(2)), int(dmy.group(1)))
    spaced = _SPACED_YMD.search(text)
    if spaced is not None:
        return _calendar(int(spaced.group(1)), int(spaced.group(2)), int(spaced.group(3)))
    return None


def _expedition_column(lines: tuple[str, ...]) -> date | None:
    """``Expedición`` as a column header, with the date on the row below it."""
    for index, line in enumerate(lines[:-1]):
        if not _EXPEDITION_HEADER.search(line) or re.search(r"\d", line):
            continue
        below = lines[index + 1]
        found = _first_calendar_date(below)
        if found is not None:
            return found
    return None


def _calendar(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def normalize_merchandise_line(text: str) -> str:
    """Collapse OCR/PDF whitespace noise before merchandise parsing."""
    cleaned = text.replace("\u00ad", "").replace("\xa0", " ").replace("\u2009", " ")
    cleaned = cleaned.replace("–", "-").replace("—", "-")
    cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()
    # OCR often glues the table header onto the first product row.
    return strip_column_header_prefix(cleaned)


def strip_column_header_prefix(text: str) -> str:
    """Drop a leading run of column titles glued onto a product (or keep text unchanged).

    Example: ``1 ITEM CODIGO … TOTAL LIPTOSA NIDO …`` → ``1 LIPTOSA NIDO …``.
    Requires at least ``_MIN_HEADER_STRIP`` header tokens so a lone ``TOTAL`` /
    ``IVA`` product word is not eaten.
    """
    tokens = text.split()
    if len(tokens) < _MIN_HEADER_STRIP + 1:
        return text
    start = 0
    # Preserve a short row index (``1``, ``12``) before the header run.
    if _NUMBER_TOKEN.fullmatch(tokens[0]) and len(tokens[0]) <= 4:
        start = 1
    header_end = start
    while header_end < len(tokens):
        folded = _fold(tokens[header_end])
        if not folded or folded in _HEADER_WORDS:
            header_end += 1
            continue
        break
    stripped_count = header_end - start
    if stripped_count < _MIN_HEADER_STRIP:
        return text
    kept = [*tokens[:start], *tokens[header_end:]]
    return " ".join(kept) if kept else text


def _build_merchandise_line(*, page_number: int, line_index: int, raw_text: str, row: _Row) -> MerchandiseLine:
    """Build one row. ``row.unit_cost`` arrives already net of any percent discount and ex-IVA."""
    feed = parse_feed_presentation(row.description, raw_text=raw_text, inline_uom=row.inline_uom)
    return MerchandiseLine(
        page_number=page_number,
        line_index=line_index,
        raw_text=raw_text,
        description=row.description,
        quantity=row.quantity,
        unit_cost=row.unit_cost,
        uom=feed.uom_code,
        sack_weight=feed.unit_weight,
        sack_weight_uom=feed.unit_weight_uom,
        package_kind=feed.package_kind if feed.package_kind != "unknown" else None,
        feed_signal=feed.feed_signal,
        production_stage=feed.inferred_stage,
        supplier_sku=row.supplier_sku,
        discount_percent=row.discount_percent,
        iva_percent=row.iva_percent,
        line_total=row.line_total,
    )


def parse_merchandise(  # pylint: disable=too-many-locals
    lines: tuple[tuple[int, int, str], ...] | list[tuple[int, int, str]],
    *,
    tax_rates: tuple[Decimal, ...] = (),
) -> tuple[MerchandiseLine, ...]:
    """Return merchandise rows in document order. Headers and totals are ignored."""
    rows = tuple(
        (page_number, line_index, normalize_merchandise_line(raw_text)) for page_number, line_index, raw_text in lines
    )
    tabular = not any(_CANT.search(raw_text) for _, _, raw_text in rows)
    parsed: list[MerchandiseLine] = []
    for index, (page_number, line_index, raw_text) in enumerate(rows):
        if not raw_text or _is_skippable(raw_text):
            continue
        bio = _BIO_LINE.match(raw_text)
        if bio is not None:
            quantity = _parse_amount(bio.group("qty"))
            description = _clean_name(bio.group("name"))
            if quantity is not None and quantity > 0 and description:
                parsed.append(
                    _build_merchandise_line(
                        page_number=page_number,
                        line_index=line_index,
                        raw_text=raw_text,
                        row=_bio_row(raw_text, bio, quantity, description),
                    )
                )
            continue
        cant = _CANT.search(raw_text)
        if cant is None:
            row = _tabular_candidate(rows, index, tax_rates) if tabular else None
            if row is not None:
                parsed.append(
                    _build_merchandise_line(page_number=page_number, line_index=line_index, raw_text=raw_text, row=row)
                )
            continue
        quantity = _parse_amount(cant.group(1))
        description = _description(rows, index, raw_text)
        if quantity is None or quantity <= 0 or not description:
            continue
        parsed.append(
            _build_merchandise_line(
                page_number=page_number,
                line_index=line_index,
                raw_text=raw_text,
                row=_Row(description, quantity, _unit_cost_near(rows, index, raw_text, quantity, tax_rates)),
            )
        )
    return tuple(parsed)


class _Row(NamedTuple):
    """A row read from one physical line, before it becomes a ``MerchandiseLine``.

    ``unit_cost`` is already net of ``discount_percent`` and ex-IVA. ``iva_percent`` and
    ``line_total`` are the IVA column and printed total the row reconciled with, when known.
    """

    description: str
    quantity: Decimal
    unit_cost: Decimal | None
    inline_uom: str | None = None
    supplier_sku: str | None = None
    discount_percent: Decimal | None = None
    iva_percent: Decimal | None = None
    line_total: Decimal | None = None


class _Priced(NamedTuple):
    """A (quantity, unit) pair that reconciles with a printed total, and the tax columns read with it."""

    quantity: Decimal
    unit: Decimal
    total: Decimal | None = None
    discount_percent: Decimal | None = None
    iva_percent: Decimal | None = None


# (discount percent, IVA percent). ``None`` means the row did not print or reconcile that column.
_TaxReading = tuple[Decimal | None, Decimal | None]


def _tabular_candidate(
    rows: tuple[tuple[int, int, str], ...],
    index: int,
    tax_rates: tuple[Decimal, ...],
) -> _Row | None:
    """The first layout that reads this line. The order is the order the layouts were added in."""
    raw_text = rows[index][2]
    found: _Row | None = None
    if (coded := _factory_hka_row(raw_text)) is not None:
        found = coded
    elif (tabular := _tabular_row(raw_text, tax_rates)) is not None:
        found = tabular
    elif (dense := _dense_sku_row(raw_text, tax_rates)) is not None:
        found = dense._replace(supplier_sku=_dense_sku(raw_text))
    elif (alpha := _alpha_sku_row(raw_text, tax_rates)) is not None:
        found = alpha
    elif (bracket := _bracket_sku_row(raw_text, tax_rates)) is not None:
        found = bracket
    elif (bio_split := _bio_split_row(rows, index, tax_rates)) is not None:
        found = _Row(*bio_split)
    return found


def _bracket_sku(raw_text: str) -> str | None:
    """The bracketed supplier code that leads a row, or None."""
    match = _BRACKET_SKU_LEAD.match(raw_text.strip())
    return match.group("sku") if match is not None else None


def _dense_sku(raw_text: str) -> str | None:
    """The hyphenated supplier code that leads a dense row, or None."""
    match = _DENSE_SKU_LEAD.match(raw_text.strip())
    return match.group("sku") if match is not None else None


def _same_sku(left: str | None, right: str | None) -> bool:
    return bool(left and right and left.strip().casefold() == right.strip().casefold())


def match_supplier_item(
    description: str,
    candidates: tuple[SupplierItemCandidate, ...] | list[SupplierItemCandidate],
    *,
    supplier_sku: str | None = None,
) -> SupplierItemCandidate | None:
    """Bind a description to one supplier item. Ambiguous ties stay unmatched.

    The supplier's own code is the surest key, so a row with a code is bound to the one item that has
    that supplier SKU, whatever the name says. When no item has the code, or several do, the names decide
    (among the items sharing the code, if there are any).
    """
    if supplier_sku:
        coded = [item for item in candidates if _same_sku(item.supplier_sku, supplier_sku)]
        if len(coded) == 1:
            return coded[0]
        if coded:
            candidates = coded
    folded = _fold(description)
    if len(folded) < 4:
        return None
    hits = [item for item in candidates if _names_align(folded, _fold(item.name))]
    if not hits:
        return _match_similar(description, candidates)
    if len(hits) == 1:
        return hits[0]
    ranked = sorted(hits, key=lambda item: len(_fold(item.name)), reverse=True)
    if len(_fold(ranked[0].name)) > len(_fold(ranked[1].name)):
        return ranked[0]
    return None


_TOKEN_TYPO_MIN = 85
_TYPO_TOKEN_MIN_LENGTH = 5
_MAX_EXTRA_WORDS = 3
_MIN_SHARED_WORDS = 2
_MIN_SIZED_SHARED_WORDS = 1
_UNIT_ALIASES = {
    "LT": "L",
    "LTS": "L",
    "LITRO": "L",
    "LITROS": "L",
    "UN": "UND",
    "UNID": "UND",
    "BTO": "BTO",
    "BTOS": "BTO",
    "BULTO": "BTO",
    "BULTOS": "BTO",
    "SACO": "BTO",
    "SACOS": "BTO",
    "KGS": "KG",
    "KILO": "KG",
    "KILOS": "KG",
    "TONELADA": "TON",
    "TONELADAS": "TON",
    "TM": "TON",
    "LBS": "LB",
}
_UNIT_TOKENS = frozenset({"ML", "L", "KG", "G", "GR", "MG", "CC", "BTO", "TON", "LB", "M3"})
_FILLER_TOKENS = frozenset({"X", "DE", "DEL", "LA", "EL", "Y", "CON", "PARA"})
_PARENTHETICAL = re.compile(r"\([^)]*\)")
_DIGIT_EDGE = re.compile(r"(?<=\d)(?=[A-Za-z])|(?<=[A-Za-z])(?=\d)")


@dataclass(frozen=True, slots=True)
class _NameShape:
    words: tuple[str, ...]
    numbers: frozenset[str]
    units: frozenset[str]


def _shape(value: str) -> _NameShape:
    """Brand words, size numbers and units of a product name, without pack wording in brackets."""
    text = _fold(_DIGIT_EDGE.sub(" ", _PARENTHETICAL.sub(" ", value)))
    words: list[str] = []
    numbers: set[str] = set()
    units: set[str] = set()
    for token in text.split():
        token = _UNIT_ALIASES.get(token, token)
        if token in _FILLER_TOKENS:
            continue
        if token.isdigit():
            numbers.add(token.lstrip("0") or "0")
        elif token in _UNIT_TOKENS:
            units.add(token)
        else:
            words.append(token)
    return _NameShape(tuple(words), frozenset(numbers), frozenset(units))


def _same_word(left: str, right: str) -> bool:
    """Equal words, or a near-identical long word (a one-letter typo such as FORERIS/FORCERIS)."""
    if left == right:
        return True
    if min(len(left), len(right)) < _TYPO_TOKEN_MIN_LENGTH:
        return False
    return fuzz.ratio(left, right) >= _TOKEN_TYPO_MIN


def names_describe_same_product(left: str, right: str) -> bool:
    """True when two product names differ only by pack wording or a small typo.

    Sizes and units must agree. Each name's brand words must be found in the other, so a
    different variant (a colour, a size word, another brand) is never treated as the same.
    """
    one, two = _shape(left), _shape(right)
    if not one.words or not two.words or one.numbers != two.numbers:
        return False
    if one.units and two.units and one.units != two.units:
        return False
    if not _same_word(one.words[0], two.words[0]):
        return False
    pending = list(two.words)
    leftover_one: list[str] = []
    shared = 0
    for word in one.words:
        found = next((other for other in pending if _same_word(word, other)), None)
        if found is None:
            leftover_one.append(word)
        else:
            pending.remove(found)
            shared += 1
    needed = _MIN_SHARED_WORDS if not one.numbers else _MIN_SIZED_SHARED_WORDS
    if shared < min(needed, len(one.words), len(two.words)) or (leftover_one and pending):
        return False
    return len(leftover_one) + len(pending) <= _MAX_EXTRA_WORDS


def _match_similar(
    description: str,
    candidates: tuple[SupplierItemCandidate, ...] | list[SupplierItemCandidate],
) -> SupplierItemCandidate | None:
    """Fuzzy fallback when no item name contains the description. Needs exactly one near match."""
    hits = [item for item in candidates if names_describe_same_product(description, item.name)]
    return hits[0] if len(hits) == 1 else None


def _bio_split_row(
    rows: tuple[tuple[int, int, str], ...],
    index: int,
    extra_rates: tuple[Decimal, ...] = (),
) -> tuple[str, Decimal, Decimal] | None:
    """Bioaditivos split OCR: ``NAME unit PRINCI total`` then ``2.00 seller …``."""
    match = _BIO_NAME_PRICE.match(rows[index][2].strip())
    if match is None or index + 1 >= len(rows):
        return None
    qty_match = _BIO_QTY_NEXT.match(rows[index + 1][2].strip())
    if qty_match is None:
        return None
    quantity = _parse_amount(qty_match.group("qty"))
    unit_cost = _parse_amount(match.group("unit"))
    total = _parse_amount(match.group("total"))
    description = _clean_name(match.group("name"))
    if quantity is None or quantity <= 0 or unit_cost is None or unit_cost <= 0:
        return None
    if total is None or not _is_name(description):
        return None
    rates = _rates_for_columns([quantity, unit_cost, total], extra_rates)
    if not _reconciles(quantity * unit_cost, total, rates):
        return None
    return description, quantity, unit_cost


def _tabular_row(
    raw_text: str,
    extra_rates: tuple[Decimal, ...] = (),
) -> _Row | None:
    """Index, codes, name, numeric columns (with optional inline UOM). Skip ambiguous rows."""
    match = _ROW_INDEX.match(raw_text.strip())
    if match is None or int(match.group("index")) == 0:
        return None
    tokens = match.group("rest").split()
    return _name_qty_unit_from_tokens(tokens, extra_rates) or _total_before_unit_row(tokens)


_NEXT_MONEY = re.compile(r"\s+(?P<amount>\d{1,3}(?:[.,]\d{3})*[.,]\d{2})\b")


_BIO_TAIL_TAX = re.compile(
    r"^\s*(?P<disc>\d{1,3}(?:[.,]\d+)?)\s*%"
    r"(?:\s+(?P<sku>[A-Z0-9][A-Z0-9-]{2,}))?"
    r"\s+(?P<iva>\d{1,3}(?:[.,]\d+)?)\s*%"
    r"\s+(?P<total>\d[\d.,]*)",
    re.IGNORECASE,
)


def _bio_row(raw_text: str, bio: re.Match[str], quantity: Decimal, description: str) -> _Row:
    """Build a ``_Row`` for a ``_BIO_LINE`` match, reading Bioaditivos's trailing ``desc% [SKU] iva% total``."""
    unit = _bio_unit(raw_text, bio, quantity)
    tail = _BIO_TAIL_TAX.match(raw_text[bio.end() :])
    if tail is None or unit is None:
        return _Row(description, quantity, unit)
    disc = _parse_amount(tail.group("disc"))
    iva = _parse_amount(tail.group("iva"))
    total = _parse_amount(tail.group("total"))
    discount_percent = disc if disc is not None and 0 < disc <= _MAX_PERCENT_DISCOUNT else None
    iva_percent = iva if iva is not None and 0 <= iva <= _HUNDRED else None
    sku = tail.group("sku")
    net_unit = _net_unit(unit, discount_percent) if discount_percent is not None else unit
    return _Row(
        description,
        quantity,
        net_unit,
        supplier_sku=sku,
        discount_percent=discount_percent,
        iva_percent=iva_percent,
        line_total=total,
    )


def _bio_unit(raw_text: str, bio: re.Match[str], quantity: Decimal | None) -> Decimal | None:
    """The unit of a ``NAME qty amount`` row. Nutrifarm prints the line total first: ``3.00 56,520.00 18,840.00``.

    The first amount is the total, and the next one the unit, only when ``qty × next`` is that first amount.
    Any other row keeps the first amount as its unit.
    """
    first = _parse_amount(bio.group("unit"))
    if first is None or quantity is None or quantity <= 1:
        return first
    following = _NEXT_MONEY.match(raw_text[bio.end() :])
    second = _parse_amount(following.group("amount")) if following is not None else None
    if second is not None and 0 < second < first and _close(quantity * second, first):
        return second
    return first


def _factory_hka_row(raw_text: str) -> _Row | None:
    """The Factory HKA row. The unit is ex-IVA and the printed total carries the row's tax.

    The row is read only when ``qty × unit - discount`` is the total, or the total less the printed tax.
    The code column is the supplier's own code, so the row binds to the item that has it. The IVA
    column is read only when it is IVA (a ``tax`` label of ``ICA`` is a municipal tax, not VAT).
    """
    match = _FACTORY_HKA_ROW.match(raw_text.strip())
    if match is None:
        return None
    quantity = _parse_amount(match.group("qty"))
    unit = _parse_amount(match.group("unit"))
    tax_amount = _parse_amount(match.group("tax_amount"))
    total = _parse_amount(match.group("total"))
    discount = _parse_amount(match.group("discount")) if match.group("discount") else Decimal("0")
    if quantity is None or unit is None or tax_amount is None or total is None or discount is None:
        return None
    if not 0 < quantity <= _MAX_QUANTITY or unit <= 0:
        return None
    description = _clean_name(match.group("name"))
    if not _is_name(description):
        return None
    net = quantity * unit - discount
    if net <= 0 or not (_close(net, total) or _close(net + tax_amount, total)):
        return None
    unit_cost = unit if discount == 0 else (net / quantity).quantize(_EXACT_UNIT_PLACES, ROUND_HALF_UP)
    gross = quantity * unit
    discount_percent = (discount * _HUNDRED / gross).quantize(_UNIT_PERCENT_PLACES, ROUND_HALF_UP) if discount else None
    iva_percent = _parse_amount(match.group("rate")) if match.group("tax").upper() == "IVA" else None
    return _Row(
        description,
        quantity,
        unit_cost,
        supplier_sku=match.group("sku"),
        discount_percent=discount_percent,
        iva_percent=iva_percent,
        line_total=total,
    )


def _total_before_unit_row(tokens: list[str]) -> _Row | None:
    """Nutrifarm: ``NAME qty total unit tax`` (the line total is printed before the unit price).

    The quantity, then two adjacent columns that are its total and its unit. Exactly one such triple
    must hold, and it holds without any tax, so a row with other numbers is never guessed.
    """
    cut, numeric_tokens, inline_uom, _percents = _split_trailing_amount_tokens(tokens)
    name_tokens = tokens[:cut]
    while name_tokens and not _LETTERS.search(name_tokens[0]):
        name_tokens.pop(0)
    description = _clean_name(" ".join(name_tokens))
    if not _is_name(description):
        return None
    amounts = [
        value for value in (_column_amount(token) for token in numeric_tokens) if value is not None and value > 0
    ]
    found: set[tuple[Decimal, Decimal]] = set()
    for total_at in range(1, len(amounts) - 1):
        total, unit = amounts[total_at], amounts[total_at + 1]
        if unit > total:
            continue
        for quantity in amounts[:total_at]:
            if quantity <= _MAX_QUANTITY and _close(quantity * unit, total):
                found.add((quantity, unit))
    if len(found) != 1:
        return None
    quantity, unit = found.pop()
    return _Row(description, quantity, unit, inline_uom=inline_uom)


def _alpha_sku_row(
    raw_text: str,
    extra_rates: tuple[Decimal, ...] = (),
) -> _Row | None:
    """Alphanumeric SKU lead: ``IAA38 CATETER … UND 50 … $1,646 … $82,300``."""
    match = _ALPHA_SKU_LEAD.match(raw_text.strip())
    if match is None:
        return None
    return _name_qty_unit_from_tokens(match.group("rest").split(), extra_rates)


def _bracket_sku_row(
    raw_text: str,
    extra_rates: tuple[Decimal, ...] = (),
) -> _Row | None:
    """``[SKU] NAME qty $ unit IVA% $ total`` (Odoo) and ``REF idx. [SKU] NAME qty … total`` (Jasper).

    The unit is returned ex-IVA. When the row prints a rate before its IVA column
    (``5% IVA``) and the line total is ``qty × unit``, that unit already includes
    the tax, so it is divided by ``1 + rate``. Other rows keep the unit as printed.
    Returns None unless exactly one (quantity, unit) pair reconciles with the total.
    """
    match = _BRACKET_SKU_LEAD.match(raw_text.strip())
    if match is None:
        return None
    tokens = match.group("rest").split()
    end = _bracket_name_end(tokens)
    cut, column_tokens = _bracket_columns(tokens, end)
    columns = [_column_amount(token) for token in column_tokens]
    if any(value is None for value in columns):
        return None
    values = [value for value in columns if value is not None]
    printed_rate = _printed_iva_rate(match.group("rest"))
    reconciled = _reconcile_bracket_columns(values, extra_rates, printed_rate)
    if reconciled is None:
        return None
    qty_at, quantity, unit = reconciled
    if not 0 < quantity <= _MAX_QUANTITY or unit <= 0:
        return None
    # Numbers before the quantity column are part of the name (``LECHON PDO MDO 140``).
    description = _bracket_description(tokens, cut, end, column_tokens[:qty_at])
    if not _is_name(description):
        return None
    return _Row(
        description,
        quantity,
        unit,
        supplier_sku=_bracket_sku(raw_text),
        iva_percent=printed_rate,
        line_total=values[-1],
    )


def _bracket_name_end(tokens: list[str]) -> int:
    """Index where trailing name noise starts: up to two words such as ``PDO`` or a glued header."""
    end = len(tokens)
    while end > 0 and _fold(tokens[end - 1]) in (_TRAILING_NAME_WORDS | _GLUED_HEADER_WORDS) and len(tokens) - end < 2:
        end -= 1
    return end


def _bracket_columns(tokens: list[str], end: int) -> tuple[int, list[str]]:
    """Right-to-left walk over the numeric columns before ``end``. Returns (name cut, columns in order).

    Tax labels, ``$``/``%`` signs and ``N%`` tokens are skipped. The walk stops at the first word.
    """
    cut = end
    column_tokens: list[str] = []
    while cut > 0:
        tok = tokens[cut - 1]
        if tok in {"$", "%"} or _fold(tok) in _TAX_LABELS or _PERCENT_TOKEN.match(tok):
            cut -= 1
            continue
        if _currency_amount_token(tok) is None:
            break
        column_tokens.append(tok)
        cut -= 1
    column_tokens.reverse()
    return cut, column_tokens


def _printed_iva_rate(rest: str) -> Decimal | None:
    """The VAT percent printed right before its IVA column (``5% IVA``), if any."""
    rate_match = _INLINE_RATE_BEFORE_TAX.search(rest)
    return _parse_amount(rate_match.group("rate")) if rate_match is not None else None


def _reconcile_bracket_columns(
    values: list[Decimal],
    extra_rates: tuple[Decimal, ...],
    printed_rate: Decimal | None,
) -> tuple[int, Decimal, Decimal] | None:
    """(quantity column index, quantity, ex-IVA unit) for the one pair that reconciles with the total."""
    # The printed IVA % is a reconciliation rate too. It is dropped from the column walk,
    # so without this an ex-IVA unit against a tax-inclusive total would never reconcile.
    rate_candidates = (*extra_rates, printed_rate) if printed_rate is not None else extra_rates
    pair = _single_column_pair(values, _rates_for_columns(values, rate_candidates))
    if pair is None:
        return None
    qty_at, unit_at = pair
    quantity, unit, total = values[qty_at], values[unit_at], values[-1]
    if printed_rate is not None and printed_rate > 0 and _close(quantity * unit, total):
        # The printed unit already carries the IVA, so the net unit is unit / (1 + rate).
        net = unit / (Decimal("1") + printed_rate / Decimal("100"))
        unit = net.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return qty_at, quantity, unit


def _bracket_description(tokens: list[str], cut: int, end: int, prefix: list[str]) -> str:
    """Name = leading words, numbers that sit before the quantity column, then trailing name words."""
    trailing = [tok for tok in tokens[end:] if _fold(tok) not in _GLUED_HEADER_WORDS]
    return _clean_name(" ".join([*tokens[:cut], *prefix, *trailing]))


def _single_column_pair(
    values: list[Decimal],
    rates: tuple[Decimal, ...],
) -> tuple[int, int] | None:
    """Index of (quantity, unit) that reconciles with the printed line total (the last column).

    Only the last column is the line total. Earlier columns are never used as a total, so a
    gross or subtotal column cannot be mistaken for it. The pair must be unique by value.
    """
    if len(values) < 3:
        return None
    total_at = len(values) - 1
    total = values[total_at]
    if total <= 0:
        return None
    found: dict[tuple[Decimal, Decimal], tuple[int, int]] = {}
    for qty_at in range(total_at):
        quantity = values[qty_at]
        if quantity <= 0 or quantity > _MAX_QUANTITY:
            continue
        for unit_at in range(qty_at + 1, total_at):
            unit = values[unit_at]
            if unit <= 0:
                continue
            if _reconciles(quantity * unit, total, rates):
                found.setdefault((quantity, unit), (qty_at, unit_at))
    if len(found) != 1:
        return None
    return next(iter(found.values()))


def _name_qty_unit_from_tokens(
    tokens: list[str],
    extra_rates: tuple[Decimal, ...] = (),
) -> _Row | None:
    """Split trailing money/qty/percent columns from a product name; require one reconciling pair."""
    cut, numeric_tokens, inline_uom, percents = _split_trailing_amount_tokens(tokens)
    name_tokens = tokens[:cut]
    while name_tokens and not _LETTERS.search(name_tokens[0]):
        name_tokens.pop(0)
    description = _clean_name(" ".join(name_tokens))
    if not _is_name(description):
        return None
    amounts = [_column_amount(token) for token in numeric_tokens]
    priced = _reconciled_pair(amounts, extra_rates, percents)
    if priced is None:
        return None
    return _Row(
        description,
        priced.quantity,
        _net_unit(priced.unit, priced.discount_percent),
        inline_uom=inline_uom,
        discount_percent=priced.discount_percent,
        iva_percent=priced.iva_percent,
        line_total=priced.total,
    )


def _net_unit(unit: Decimal, discount_percent: Decimal | None) -> Decimal:
    """The unit price after a percent line discount, kept to six places like the Factory HKA unit."""
    if not discount_percent:
        return unit
    return (unit * (_HUNDRED - discount_percent) / _HUNDRED).quantize(_EXACT_UNIT_PLACES, ROUND_HALF_UP)


def _percent_value(token: str) -> Decimal | None:
    """The number of a percent column (``19%``, ``0,00%``), or None for any other token."""
    match = _PERCENT_VALUE.fullmatch(token)
    return _parse_amount(match.group("value")) if match is not None else None


def _split_trailing_amount_tokens(
    tokens: list[str],
) -> tuple[int, list[str], str | None, tuple[Decimal, ...]]:
    """Walk right→left over qty, price, and percent columns; allow one UoM and skip ``$`` crumbs.

    A percent column is ``19%`` or a number followed by a ``%`` sign (``0,00 %``). It is returned
    apart from the amounts, so a discount or IVA column never becomes a quantity or a unit price.
    """
    cut = len(tokens)
    numeric_tokens: list[str] = []
    percents: list[Decimal] = []
    inline_uom: str | None = None
    uom_skips = 0
    awaiting_percent = False
    while cut:
        tok = tokens[cut - 1]
        if tok == "$":
            cut -= 1
            continue
        if tok == "%":
            awaiting_percent = True
            cut -= 1
            continue
        glued = _percent_value(tok)
        if glued is not None:
            percents.append(glued)
            cut -= 1
            continue
        amount_tok = _currency_amount_token(tok)
        if amount_tok is not None:
            if awaiting_percent:
                value = _parse_amount(amount_tok)
                if value is not None:
                    percents.append(value)
                awaiting_percent = False
            else:
                numeric_tokens.append(amount_tok)
            cut -= 1
            continue
        folded = _fold(tok)
        if folded == "IVA":
            # The IVA column header sits between the rate and the tax amount (``19% IVA 71.400``).
            cut -= 1
            continue
        if folded in _COLUMN_UOM_TOKENS and uom_skips < 1:
            inline_uom = _INLINE_UOM_MAP.get(folded, inline_uom)
            uom_skips += 1
            awaiting_percent = False
            cut -= 1
            continue
        break
    numeric_tokens.reverse()
    percents.reverse()
    return cut, numeric_tokens, inline_uom, tuple(percents)


def _currency_amount_token(token: str) -> str | None:
    """Return the numeric payload of ``61,390.00`` / ``$49.162``; else None."""
    match = _CURRENCY_AMOUNT.fullmatch(token)
    if match is None:
        return None
    return match.group("amount")


def _dense_sku_row(
    raw_text: str,
    extra_rates: tuple[Decimal, ...] = (),
) -> _Row | None:
    """SKU-first OCR row: ``11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL … UNIDAD``.

    The leading block holds the quantity and price columns, and may hold ``N%`` IVA or discount columns.
    """
    match = _DENSE_SKU_LEAD.match(raw_text.strip())
    if match is None:
        return None
    tokens = match.group("rest").split()
    cut = 0
    while cut < len(tokens) and (
        _currency_amount_token(tokens[cut]) is not None or _percent_value(tokens[cut]) is not None or tokens[cut] == "%"
    ):
        cut += 1
    amount_tokens, percents = _leading_columns(tokens[:cut])
    if len(amount_tokens) < 2:
        return None
    amount_tokens, desc_tokens = _with_trailing_unit(amount_tokens, tokens[cut:], extra_rates)
    description = _clean_name(" ".join(desc_tokens))
    if not _is_name(description):
        return None
    amounts = [_column_amount(token) for token in amount_tokens]
    priced = _reconciled_pair(amounts, extra_rates, percents)
    if priced is None:
        triple = _dense_total_before_unit(amounts, extra_rates)
        if triple is not None:
            priced = _Priced(triple[0], triple[1], total=triple[2])
    if priced is None:
        positive = [value for value in amounts if value is not None and value > 0]
        # Unit == line total implies quantity 1 (common when qty column is buried).
        if len(positive) >= 2 and _close(positive[-2], positive[-1]):
            priced = _Priced(Decimal("1"), positive[-1], total=positive[-2])
    if priced is None:
        return None
    discount_percent = priced.discount_percent
    iva_percent = priced.iva_percent
    if discount_percent is None and iva_percent is None and not percents:
        discount_percent, iva_percent = _ivanagro_discount_and_iva(amount_tokens, amounts)
    return _Row(
        description,
        priced.quantity,
        _net_unit(priced.unit, discount_percent),
        discount_percent=discount_percent,
        iva_percent=iva_percent,
        line_total=priced.total,
    )


def _with_trailing_unit(
    amount_tokens: list[str],
    desc_tokens: list[str],
    extra_rates: tuple[Decimal, ...],
) -> tuple[list[str], list[str]]:
    """Recover a trailing unit price pushed past a long Ivanagro item description."""
    if len(amount_tokens) == 4 and len(desc_tokens) >= 2 and _currency_amount_token(desc_tokens[-1]) is not None:
        candidate_tokens = [*amount_tokens, desc_tokens[-1]]
        candidate_amounts = [_column_amount(token) for token in candidate_tokens]
        if _dense_total_before_unit(candidate_amounts, extra_rates) is not None:
            return candidate_tokens, desc_tokens[:-1]
    return amount_tokens, desc_tokens


_IVANAGRO_IVA_PREFIXES = ("19", "8", "5", "0")


def _ivanagro_discount_and_iva(
    amount_tokens: list[str],
    amounts: list[Decimal | None],
) -> tuple[Decimal | None, Decimal | None]:
    """Decode Ivanagro's 5-column leading block: ``qty desc% iva+row# total unit``.

    In Ivanagro's SAP/Facture PDFs, the ``IVA`` column (``0``, ``5``, ``19``) is concatenated with
    the 1-based row number (``01``, ``53``, ``196``, ``010``, ``191``). Returns ``(discount%, iva%)``.
    """
    if len(amount_tokens) != 5:
        return None, None
    disc_val = amounts[1]
    discount_percent = disc_val if disc_val is not None and 0 < disc_val <= _MAX_PERCENT_DISCOUNT else None
    iva_tok = amount_tokens[2]
    iva_percent: Decimal | None = None
    if iva_tok.isdigit():
        if iva_tok in _IVANAGRO_IVA_PREFIXES:
            iva_percent = Decimal(iva_tok)
        else:
            for prefix in _IVANAGRO_IVA_PREFIXES:
                if iva_tok.startswith(prefix):
                    rest = iva_tok[len(prefix) :]
                    if rest.isdigit() and int(rest) >= 1:
                        iva_percent = Decimal(prefix)
                        break
    return discount_percent, iva_percent


def _leading_columns(tokens: list[str]) -> tuple[list[str], tuple[Decimal, ...]]:
    """Split a leading numeric block into amount tokens and percent columns. A ``%`` sign closes its number."""
    amount_tokens: list[str] = []
    percents: list[Decimal] = []
    index = 0
    while index < len(tokens):
        tok = tokens[index]
        glued = _percent_value(tok)
        if glued is not None:
            percents.append(glued)
        elif tok == "%":
            pass
        elif index + 1 < len(tokens) and tokens[index + 1] == "%" and _currency_amount_token(tok) is not None:
            value = _parse_amount(_currency_amount_token(tok) or "")
            if value is not None:
                percents.append(value)
            index += 1
        else:
            amount_tokens.append(tok)
        index += 1
    return amount_tokens, tuple(percents)


def _dense_total_before_unit(
    amounts: list[Decimal | None],
    extra_rates: tuple[Decimal, ...] = (),
) -> tuple[Decimal, Decimal, Decimal] | None:
    """Ivanagro promo rows print ``total unit`` (qty × last = penultimate, optionally after ``desc%``)."""
    positive = [value for value in amounts if value is not None and value > 0]
    if len(positive) < 3:
        return None
    total, unit = positive[-2], positive[-1]
    rates = _rates_for_columns(positive, extra_rates)
    found: set[tuple[Decimal, Decimal]] = set()
    for quantity in positive[:-2]:
        if quantity > _MAX_QUANTITY:
            continue
        if _reconciles(quantity * unit, total, rates):
            found.add((quantity, unit))
    if not found and len(amounts) == 5:
        qty, disc = amounts[0], amounts[1]
        if (
            qty is not None
            and 0 < qty <= _MAX_QUANTITY
            and disc is not None
            and 0 < disc <= _MAX_PERCENT_DISCOUNT
            and _close_tight(qty * unit * (_HUNDRED - disc) / _HUNDRED, total)
        ):
            return qty, unit, total
    if len(found) != 1:
        return None
    quantity, unit = found.pop()
    return quantity, _exact_unit(quantity, unit, total), total


def _exact_unit(quantity: Decimal, unit: Decimal, total: Decimal) -> Decimal:
    """The unit price behind a row total when the printed unit is rounded to whole pesos.

    ``475 × 113`` is not the row total ``53,884`` (the unit is ``113.44``). A unit printed with decimals,
    or one far from ``total ÷ quantity`` (a tax-inclusive row), is kept as printed.
    """
    exact = total / quantity
    if exact != unit and unit == unit.to_integral_value() and abs(exact - unit) <= _HALF_PESO:
        return exact.quantize(_EXACT_UNIT_PLACES, ROUND_HALF_UP)
    return unit


def _column_amount(token: str) -> Decimal | None:
    amount_tok = _currency_amount_token(token) or token
    digits = re.sub(r"\D", "", amount_tok)
    if len(digits) >= 8 and amount_tok.isdigit():
        return None
    return _parse_amount(amount_tok)


def _reconciled_pair(
    amounts: list[Decimal | None],
    extra_rates: tuple[Decimal, ...],
    percents: tuple[Decimal, ...] = (),
) -> _Priced | None:
    """Unique (quantity, unit) that reconciles with a trailing line total.

    Accepts bare product, IVA uplift, peso line-discount, or percent discount
    against the last amount and, when needed, earlier gross/neto totals. The row's
    percent columns are candidate IVA rates and percent discounts; the pair is kept
    only when a combination of them explains the total. A pair that reconciles with
    no percent column keeps the readings it always had.
    """
    positive = [value for value in amounts if value is not None and value > 0]
    if len(positive) < 2:
        return None
    rates = _rates_for_columns(positive, (*extra_rates, *_iva_candidates(percents)))
    # Prefer the printed line total (last), then earlier gross/neto columns.
    earliest = max(len(positive) - 4, 1)
    for total_at in range(len(positive) - 1, earliest - 1, -1):
        total = positive[total_at]
        columns = positive[:total_at]
        if len(columns) < 2:
            continue
        found = _pair_readings(columns, total, _discount_candidates(percents), rates)
        if len(found) == 1:
            (quantity, unit), readings = next(iter(found.items()))
            discount, rate = _preferred_reading(readings)
            return _Priced(
                quantity,
                unit,
                total,
                discount,
                rate if rate is not None else _printed_iva(percents, discount),
            )
    return None


def _pair_readings(
    columns: list[Decimal],
    total: Decimal,
    discounts: tuple[Decimal, ...],
    rates: tuple[Decimal, ...],
) -> dict[tuple[Decimal, Decimal], set[_TaxReading]]:
    """Every (quantity, unit) pair among ``columns`` that reconciles with ``total``, with its readings.

    A pair that reconciles only through a peso or percent discount column, with no tax reading,
    is recorded with the bare reading ``(None, None)``.
    """
    found: dict[tuple[Decimal, Decimal], set[_TaxReading]] = {}
    for qty_at, quantity in enumerate(columns):
        if quantity > _MAX_QUANTITY:
            continue
        for unit_at in range(qty_at + 1, len(columns)):
            unit = columns[unit_at]
            expected = quantity * unit
            readings = _tax_readings(expected, total, discounts, rates)
            if readings:
                found.setdefault((quantity, unit), set()).update(readings)
                continue
            if any(_discount_reads(expected, disc, total) for disc in columns[unit_at + 1 :]):
                found.setdefault((quantity, unit), set()).add((None, None))
    return found


def _discount_reads(expected: Decimal, disc: Decimal, total: Decimal) -> bool:
    """Whether a peso or percent discount column ``disc`` takes ``expected`` down to ``total``."""
    if disc >= expected:
        return False
    if _close(expected - disc, total):
        return True
    return 0 < disc <= _MAX_PERCENT_DISCOUNT and _close(expected * (1 - disc / _HUNDRED), total)


def _iva_candidates(percents: tuple[Decimal, ...]) -> tuple[Decimal, ...]:
    """Percent columns that can be an IVA rate (0 < rate <= 100)."""
    return tuple(value for value in percents if 0 < value <= _HUNDRED)


def _discount_candidates(percents: tuple[Decimal, ...]) -> tuple[Decimal, ...]:
    """Percent columns that can be a line discount (0 < discount <= the percent ceiling)."""
    return tuple(dict.fromkeys(value for value in percents if 0 < value <= _MAX_PERCENT_DISCOUNT))


def _tax_readings(
    expected: Decimal,
    total: Decimal,
    discounts: tuple[Decimal, ...],
    rates: tuple[Decimal, ...],
) -> set[_TaxReading]:
    """Every (discount, IVA) reading under which ``expected`` reconciles with ``total``.

    With no discount, the bare and IVA-uplift checks are the ones the parser always used. A discount
    reading is checked against a tighter relative tolerance, since a discount plus an IVA rate could
    otherwise match a neighbouring total by chance.
    """
    readings: set[_TaxReading] = set()
    if _close(expected, total):
        readings.add((None, None))
    for rate in rates:
        if 0 < rate <= _HUNDRED and _close(expected * (1 + rate / _HUNDRED), total):
            readings.add((None, rate))
    for discount in discounts:
        for iva in (None, *(value for value in rates if 0 < value <= _HUNDRED)):
            factor = (_HUNDRED - discount) / _HUNDRED * (1 + (iva or Decimal("0")) / _HUNDRED)
            if _close_tight(expected * factor, total):
                readings.add((discount, iva))
    return readings


def _preferred_reading(readings: set[_TaxReading]) -> _TaxReading:
    """The reading that needs the fewest percents (none, then IVA only, then a discount), deterministically."""
    return min(
        readings,
        key=lambda reading: (
            reading[0] is not None,
            reading[1] is not None,
            reading[0] or Decimal("0"),
            reading[1] or Decimal("0"),
        ),
    )


def _printed_iva(percents: tuple[Decimal, ...], discount: Decimal | None) -> Decimal | None:
    """The IVA column of a row whose total did not settle it: the one non-zero percent left (or 0%).

    The discount percent is set aside. A row with two different non-zero percents left has no
    single IVA column, so none is read.
    """
    rest = {value for value in percents if value != discount}
    if not rest:
        return None
    nonzero = {value for value in rest if value > 0}
    if not nonzero:
        return Decimal("0")
    return nonzero.pop() if len(nonzero) == 1 else None


def _close_tight(expected: Decimal, actual: Decimal) -> bool:
    """Within one peso, or within ``_TAX_TOLERANCE`` of the amount, whichever is larger."""
    return abs(expected - actual) <= max(Decimal("1"), expected.copy_abs() * _TAX_TOLERANCE)


def _rates_for_columns(
    positive: list[Decimal],
    extra_rates: tuple[Decimal, ...],
) -> tuple[Decimal, ...]:
    """Merge configured rates with IVA % columns printed on the row (5 / 19)."""
    inferred = tuple(value for value in positive if value in _COMMON_TAX_RATES)
    return tuple(dict.fromkeys((*extra_rates, *inferred)))


def _reconciles(expected: Decimal, total: Decimal, rates: tuple[Decimal, ...]) -> bool:
    if _close(expected, total):
        return True
    return any(0 < rate <= 100 and _close(expected * (1 + rate / Decimal("100")), total) for rate in rates)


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


def _looks_like_price_row(text: str) -> bool:
    """Ivanagro companion row under ``CANT:`` (``PI …`` / money columns), not a code SKU line."""
    stripped = text.strip()
    if not stripped:
        return False
    if _PRICE_ROW_LEAD.match(stripped):
        return True
    return len(_money_amounts(stripped)) >= 2


def _cant_price_candidates(
    rows: tuple[tuple[int, int, str], ...],
    index: int,
    raw_text: str,
) -> list[str]:
    """Price/code row below, code row above, then the ``CANT`` row itself."""
    candidates: list[str] = []
    if index + 1 < len(rows):
        below = rows[index + 1][2].strip()
        if _CODE_LINE.match(below) or _looks_like_price_row(below):
            candidates.append(below)
    if index and _CODE_LINE.match(rows[index - 1][2].strip()):
        candidates.append(f"{rows[index - 1][2]} {raw_text}")
    candidates.append(raw_text)
    return candidates


def _unit_from_line_total(quantity: Decimal, raw_text: str) -> Decimal | None:
    """Last resort: line total ÷ quantity (promo / negative unit OCR on Ivanagro PI rows)."""
    amounts = _money_amounts(raw_text)
    if len(amounts) < 1 or quantity <= 0:
        return None
    total = amounts[-1]
    if total <= 0:
        return None
    unit = (total / quantity).quantize(Decimal("0.01"))
    if unit <= 0:
        return None
    for printed in amounts[:-1]:
        if printed > 0 and _close(printed, unit):
            return printed
    return unit


def _unit_cost_near(
    rows: tuple[tuple[int, int, str], ...],
    index: int,
    raw_text: str,
    quantity: Decimal,
    extra_rates: tuple[Decimal, ...] = (),
) -> Decimal | None:
    """Try the price/code row below, the code row above, then the ``CANT`` row itself."""
    candidates = _cant_price_candidates(rows, index, raw_text)
    for text in candidates:
        cost = _unit_cost(quantity, text, extra_rates)
        if cost is not None:
            return cost
    for text in candidates:
        cost = _discounted_unit_cost(quantity, text)
        if cost is not None:
            return cost
    for text in candidates:
        cost = _unit_from_line_total(quantity, text)
        if cost is not None:
            return cost
    return None


def _discounted_unit_cost(quantity: Decimal, raw_text: str) -> Decimal | None:
    """Net unit price when the line total is the gross price less a line discount.

    Used only after no pair reconciles. The discount must stay within ``_MAX_LINE_DISCOUNT``.
    """
    amounts = _money_amounts(raw_text)
    if quantity <= 0 or len(amounts) < 2:
        return None
    gross_unit, total = amounts[-2], amounts[-1]
    gross = gross_unit * quantity
    if gross_unit <= 0 or not gross * (1 - _MAX_LINE_DISCOUNT) <= total < gross:
        return None
    return (total / quantity).quantize(Decimal("0.01"))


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
    """True when ``actual`` is within 1% of ``expected``, with a 1-peso rounding floor for totals >= 100."""
    abs_expected = expected.copy_abs()
    floor = Decimal("1") if abs_expected >= _HUNDRED else Decimal("0")
    return abs(expected - actual) <= max(floor, abs_expected * Decimal("0.01"))


def _money_amounts(raw_text: str) -> list[Decimal]:
    cleaned = _PERCENT.sub(" ", raw_text)
    cleaned = _LOTE.sub(" ", cleaned)
    cleaned = _VENC.sub(" ", cleaned)
    cleaned = _CANT.sub(" ", cleaned)
    cleaned = cleaned.replace("$", " ")
    amounts: list[Decimal] = []
    for token in _AMOUNT.findall(cleaned):
        digits = re.sub(r"\D", "", token)
        if len(digits) >= 8:
            continue
        parsed = _parse_amount(token)
        if parsed is not None:
            amounts.append(parsed)
    return amounts


def parse_printed_amount(token: str) -> Decimal | None:
    """Money as printed on a document footer (thousand-dot, thousand-comma, or two decimals)."""
    return _parse_amount(token)


def _parse_amount(token: str) -> Decimal | None:  # pylint: disable=too-many-return-statements
    """Accept thousand-dot, thousand-comma, and two-decimal amounts."""
    text = token.strip().lstrip("$").strip()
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
    if len(text) > 120 or ":" in text:
        # A label such as ``Dirección:`` or ``Medios de pago:`` is invoice header text.
        return False
    return len(_LETTERS.findall(text)) >= 4


def _is_skippable(text: str) -> bool:
    if not text or _DATE.match(text):
        return True
    if is_receipt_boilerplate_line(text):
        return True
    folded = _fold(text)
    return _is_column_header(folded)


def _is_column_header(folded: str) -> bool:
    """A row made only of table column titles, such as ``VALOR UN BRUTO`` / ``ITEM CODIGO…``."""
    words = folded.split()
    if len(words) < 2:
        return False
    if all(word in _HEADER_WORDS for word in words):
        return True
    # Majority header vocabulary with no leftover product signal (glued noise crumbs).
    hits = sum(1 for word in words if word in _HEADER_WORDS)
    if hits < 3 or hits / len(words) < 0.75:
        return False
    return not has_product_signal(folded)


def _clean_name(text: str) -> str:
    without_lot = _LOTE.sub(" ", text)
    without_expiry = _VENC.sub(" ", without_lot)
    cleaned = re.sub(r"\s+", " ", without_expiry).strip(" -")
    return strip_column_header_prefix(cleaned)


def _names_align(description: str, item_name: str) -> bool:
    if len(item_name) < 4:
        return False
    return item_name in description or description in item_name


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.upper())
    letters = "".join(character for character in decomposed if not unicodedata.combining(character))
    return re.sub(r"[^A-Z0-9]+", " ", letters).strip()
