"""Generic multi-page invoice assembly. No template and no stock write.

A page break does not close an invoice or a line. A new invoice number without
a prior final-total block is ambiguous and is not split into a child import.
A repeated table header without a new invoice number is a continuation.
The generic parser never authorizes ``pending_approval`` while a boundary is ambiguous.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace

from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptSubmissionBlockedError
from piggies_vetpharma_track.domain.receipt_intelligence.text_extract import (
    METHOD_OCR_REQUIRED,
    merge_wrapped_receipt_lines,
)

SEGMENT_BOUNDARY_AMBIGUOUS = "SEGMENT_BOUNDARY_AMBIGUOUS"
TABLE_BOUNDARY_AMBIGUOUS = "TABLE_BOUNDARY_AMBIGUOUS"
PAGE_OWNERSHIP_UNRESOLVED = "PAGE_OWNERSHIP_UNRESOLVED"
INVOICE_NUMBER_MISSING = "INVOICE_NUMBER_MISSING"
TEXT_NOT_EXTRACTED = "TEXT_NOT_EXTRACTED"

BLOCKING_CODES: frozenset[str] = frozenset(
    {
        SEGMENT_BOUNDARY_AMBIGUOUS,
        TABLE_BOUNDARY_AMBIGUOUS,
        PAGE_OWNERSHIP_UNRESOLVED,
        INVOICE_NUMBER_MISSING,
        TEXT_NOT_EXTRACTED,
    }
)

SEGMENT_PROPOSED = "proposed"
SEGMENT_AMBIGUOUS = "ambiguous"

SCOPE_FINAL_PAYABLE = "final_payable"
SCOPE_PAGE_SUBTOTAL = "page_subtotal"
SCOPE_MERCHANDISE_SUBTOTAL = "merchandise_subtotal"
SCOPE_ADJUSTMENT = "adjustment"

# OCR often inserts dashed fillers between prefix and digits (``FERI---- 1876663``).
_LABELED_INVOICE = re.compile(
    r"\bNo\.?\s*:?\s*([A-Za-z]{2,12})\s*-{0,}\s*(\d{4,})\b",
    re.IGNORECASE,
)
# Classic DIAN shape: Factura … PREFIX-NUMBER (one or more hyphens so dashed OCR still matches;
# lettered prefix keeps "Resolucion 187640" out).
_PREFIXED_INVOICE = re.compile(
    r"\bFactura(?:\s+Electr[oó]nica)?(?:\s+de\s+Venta)?\s+(?:No\.?\s*:?\s*)?"
    r"([A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*)\s*-+\s*(\d{3,})\b",
    re.IGNORECASE,
)
# Compact prefix glued to digits (FE123456) — short letter prefix only, no hyphen.
_PREFIXED_INVOICE_COMPACT = re.compile(
    r"\bFactura(?:\s+Electr[oó]nica)?(?:\s+de\s+Venta)?\s+(?:No\.?\s*:?\s*)?"
    r"([A-Za-z]{2,4})(\d{4,})\b",
    re.IGNORECASE,
)
_NUMERO_FACTURA = re.compile(
    r"\b(?:n[uú]m(?:ero)?|nro)\.?\s+(?:de\s+)?factura\s*:?\s*"
    r"(?:([A-Za-z]{1,12})\s*-?\s*)?(\d{4,})\b",
    re.IGNORECASE,
)
# ``Nro. Doc.: TMCF65310`` (The Factory HKA).
_NRO_DOC = re.compile(
    r"\bnro\.?\s*doc(?:umento)?\.?\s*:?\s*(?:([A-Za-z]{1,12})\s*-?\s*)?(\d{4,})\b",
    re.IGNORECASE,
)
# ``VENTA No. 3 - 87984`` when ``FACTURA ELECTRONICA DE`` wrapped onto the previous line.
_VENTA_NO = re.compile(
    r"\bVENTA\s+No\.?\s*:?\s*([A-Za-z0-9]{1,12})\s*-\s*(\d{4,})\b",
    re.IGNORECASE,
)
_RANGE_LINE = re.compile(r"rango\s+autorizado", re.IGNORECASE)
# DIAN numbering range printed in the footer: ``NUMERACION DEL No. E300001 AL E1000000``.
_DIAN_NUMBERING_RANGE = re.compile(
    r"NUMERACI[OÓ]N\s+DEL\s+No\.?\s*([A-Za-z]{1,3})(\d{4,})\s+AL\s+([A-Za-z]{1,3})(\d{4,})",
    re.IGNORECASE,
)
# ``DESDE FERI 1850001 HASTA 2000000`` or ``desde: FE10001 hasta: FE15000``: a numbering range.
_DIAN_DESDE_HASTA = re.compile(
    r"\bDESDE\s*:?\s*([A-Za-z]{1,6})\s*-*\s*(\d{4,})\s+HASTA\s*:?\s*(?:([A-Za-z]{1,6})\s*-*\s*)?(\d{4,})\b",
    re.IGNORECASE,
)
# ``FACTURA ELECTRONICA DE VENTA No: 1855804``: digits only, the prefix is the one of the printed range.
_BARE_DIGITS_NUMBER = re.compile(r"\bNo\.?\s*:?\s*(\d{4,})\b", re.IGNORECASE)
_SALES_INVOICE_HEADING = re.compile(r"FACTURA\s+ELECTR[OÓ]NICA(?:\s+DE\s+VENTA)?", re.IGNORECASE)
# A bare prefix+digits token (for example ``E678191`` or ``AMER15600``) that is not glued to other text.
_BARE_PREFIXED_NUMBER = re.compile(r"(?<![\w.-])([A-Za-z]{1,6})(\d{4,})(?![\w-])")
# A range printed on its own line (``E300001 AL E1000000``). Its endpoints are never invoices.
_RANGE_ENDPOINT_LINE = re.compile(r"^\s*[A-Za-z]{1,3}\d{4,}\s+AL\s+[A-Za-z]{1,3}\d{4,}\b", re.IGNORECASE)
_HEADING_WINDOW_LINES = 3
_AMOUNT_ONLY = re.compile(r"\d[\d.,]*")
_TRAILING_AMOUNT = re.compile(r"(\d[\d.,]*)\s*$")
_FINAL_TOTAL = re.compile(r"valor\s+total|total\s+a\s+pagar", re.IGNORECASE)
# Start-anchored so prose ("Responsable de IVA") and column headers ("… IVA TOTAL")
# are not promoted to document totals. Optional valor/total/suma prefix for adjustments.
_TOTAL_LABEL = (
    r"(?:valor\s+total|total\s+a\s+pagar|subtotal(?:\s+p[aá]gina)?|total\s+bruto|total|"
    r"(?:(?:valor|total|suma)\s+)?"
    r"(?:iva|retenci[oó]n|retefuente|reteiva|reteica|descuento|desc\.?|flete|cargo)(?:es|s)?)"
)
_TOTAL_LINE = re.compile(rf"^\s*(?P<label>{_TOTAL_LABEL})\b", re.IGNORECASE)
# Amount printed before the label on the same line (column OCR / prior wrap merge).
_AMOUNT_THEN_LABEL = re.compile(
    rf"(?P<amount>\d[\d.,]*)\s+(?P<label>{_TOTAL_LABEL})\s*$",
    re.IGNORECASE,
)
_AMOUNT_LEAD = re.compile(r"^(?:\s|:|=|\(=\)|\$|COP\b|%\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*%)*", re.IGNORECASE)
_AMOUNT_TOKEN = re.compile(r"\d[\d.,]*(?![\w-])")
# Footer label + amount sitting to the right of left-column prose (e.g. ``SON:... SUBTOTAL 1,817,050.00``).
_TRAILING_TOTAL_LABEL = (
    r"(?:subtotal(?:\s+p[aá]gina)?|total\s+bruto|total|"
    r"retefuente|reteiva|reteica|descuento(?:s)?|desc\.?)"
)
_TRAILING_LABEL_AMOUNT = re.compile(
    rf"(?:^|\s)(?P<label>{_TRAILING_TOTAL_LABEL})\b"
    rf"(?P<tail>(?:\s|:|=|\(=\)|\$|COP\b|%\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*%)*\s*\d[\d.,]*(?![\w-]))\s*$",
    re.IGNORECASE,
)
# Footer label at the end of a line with no amount on the same line (amount sits on the line above/below).
_TRAILING_LABEL_ONLY = re.compile(rf"(?:^|\s)(?P<label>{_TRAILING_TOTAL_LABEL})\s*$", re.IGNORECASE)
_MAX_UNGROUPED_DIGITS = 7
_HEADER_TOKENS: tuple[tuple[str, str], ...] = (
    ("CÓDIGO", "CODIGO"),
    ("CODIGO", "CODIGO"),
    ("DESCRIPCIÓN", "DESCRIPCION"),
    ("DESCRIPCION", "DESCRIPCION"),
    ("CANT", "CANT"),
    ("VALOR", "VALOR"),
)


@dataclass(frozen=True, slots=True)
class PageText:
    """One page of text already chosen by the extractor or an OCR port."""

    page_number: int
    text: str


@dataclass(frozen=True, slots=True)
class InvoiceSegment:
    """A proposed invoice span. Ambiguous spans are not split into child imports."""

    invoice_number: str | None
    start_page: int
    end_page: int
    status: str


@dataclass(frozen=True, slots=True)
class TableSegment:
    """A table region. ``continuation`` means the header repeated on a later page."""

    start_page: int
    end_page: int
    header_signature: str
    continuation: bool


@dataclass(frozen=True, slots=True)
class LineFragment:
    """One physical line. ``continuation`` means a page break did not close the prior line."""

    page_number: int
    line_index: int
    raw_text: str
    continuation: bool


@dataclass(frozen=True, slots=True)
class TotalComponent:
    """A labeled total. Amount stays text so this parser does not invent money."""

    page_number: int
    label: str
    scope: str
    amount_text: str


@dataclass(frozen=True, slots=True)
class AssemblyResult:
    """Evidence for review. Blocking codes stop a later submit; they do not post stock."""

    invoice_segments: tuple[InvoiceSegment, ...]
    table_segments: tuple[TableSegment, ...]
    line_fragments: tuple[LineFragment, ...]
    totals: tuple[TotalComponent, ...]
    blocking_codes: tuple[str, ...]
    invoice_numbers: tuple[str, ...]

    @property
    def submission_blocked(self) -> bool:
        return any(code in BLOCKING_CODES for code in self.blocking_codes)


@dataclass(frozen=True, slots=True)
class _Span:
    invoice: str | None
    start_page: int
    end_page: int
    saw_final: bool


def assemble(
    pages: tuple[PageText, ...] | list[PageText],
    *,
    page_ownership_unresolved: bool = False,
) -> AssemblyResult:
    """Group pages into invoice and table spans and record boundary blocks."""
    ordered = tuple(sorted(pages, key=lambda page: page.page_number))
    codes: list[str] = []
    if page_ownership_unresolved:
        codes.append(PAGE_OWNERSHIP_UNRESOLVED)
    spans, ambiguous = _invoice_spans(ordered)
    if ambiguous:
        codes.append(SEGMENT_BOUNDARY_AMBIGUOUS)
    numbers = tuple(dict.fromkeys(number for number in (_span_numbers(ordered)) if number))
    if ordered and not numbers:
        codes.append(INVOICE_NUMBER_MISSING)
    invoices = _invoice_segments(ordered, spans, ambiguous=ambiguous)
    cut_pages = set() if ambiguous else {span.start_page for span in invoices[1:]}
    tables, table_blocked = _table_segments(ordered, cut_pages)
    if table_blocked:
        codes.append(TABLE_BOUNDARY_AMBIGUOUS)
    lines, totals = _lines_and_totals(ordered)
    return AssemblyResult(
        invoice_segments=invoices,
        table_segments=tables,
        line_fragments=lines,
        totals=totals,
        blocking_codes=tuple(dict.fromkeys(codes)),
        invoice_numbers=numbers,
    )


def assert_submission_allowed(blocking_codes: tuple[str, ...] | list[str]) -> None:
    """Refuse ``pending_approval`` while a boundary is ambiguous.

    An empty code list does not authorize finalization. The generic parser still
    stops in ``needs_review`` until a later, explicit approval command.
    """
    blocked = [code for code in blocking_codes if code in BLOCKING_CODES]
    if blocked:
        raise ReceiptSubmissionBlockedError(details={"blocking_codes": blocked})


@dataclass(frozen=True, slots=True)
class AssemblyGateRefresh:
    """Recomputed assembly gates for an already-stored extraction run."""

    blocking_codes: tuple[str, ...]
    submission_blocked: bool
    invoice_numbers: tuple[str, ...]
    invoice_segments: tuple[InvoiceSegment, ...]
    changed: bool


def refresh_assembly_gates(
    *,
    pages: Sequence[tuple[int, str, str]],
    prior_codes: Sequence[str] = (),
    prior_invoice_numbers: Sequence[str] = (),
) -> AssemblyGateRefresh:
    """Re-run assembly on stored page text so detector fixes clear stale blocks.

    ``pages`` is ``(page_number, extracted_text, input_method)``. Line/table
    evidence already written for the run is left alone; only gate fields and
    invoice segments are refreshed.
    """
    page_texts = tuple(PageText(page_number=number, text=text) for number, text, _method in pages if text is not None)
    ownership = PAGE_OWNERSHIP_UNRESOLVED in prior_codes
    assembled = assemble(page_texts, page_ownership_unresolved=ownership)
    prior_code_tuple = tuple(dict.fromkeys(str(code) for code in prior_codes))
    prior_number_tuple = tuple(
        dict.fromkeys(str(number).strip() for number in prior_invoice_numbers if str(number).strip())
    )
    # Keep a previously stored / operator-entered number when the detector finds none.
    numbers = assembled.invoice_numbers if assembled.invoice_numbers else prior_number_tuple
    codes = list(assembled.blocking_codes)
    if numbers:
        codes = [code for code in codes if code != INVOICE_NUMBER_MISSING]
    if any(method == METHOD_OCR_REQUIRED for _number, _text, method in pages):
        codes.append(TEXT_NOT_EXTRACTED)
    blocking = tuple(dict.fromkeys(codes))
    submission_blocked = any(code in BLOCKING_CODES for code in blocking)
    changed = blocking != prior_code_tuple or numbers != prior_number_tuple
    return AssemblyGateRefresh(
        blocking_codes=blocking,
        submission_blocked=submission_blocked,
        invoice_numbers=numbers,
        invoice_segments=assembled.invoice_segments,
        changed=changed,
    )


def _page_header_signature(text: str) -> str:
    """First column-header line. A sentence that mentions ``código`` and ``valor`` is not a header."""
    for line in _lines(text):
        if "." in line:
            continue
        signature = header_signature(line)
        if signature:
            return signature
    return ""


def header_signature(text: str) -> str:
    """Stable token set for a table header. One token is not a header.

    Tokens must be whole words. ``CANTIDAD`` is not the column ``CANT``.
    """
    words = {_fold_word(word) for word in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", text)}
    unique: list[str] = []
    for raw, normalized in _HEADER_TOKENS:
        if _fold_word(raw) in words and normalized not in unique:
            unique.append(normalized)
    if len(unique) < 2:
        return ""
    return "|".join(sorted(unique))


def _fold_word(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word.upper())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def _dian_numbering_ranges(pages: tuple[PageText, ...]) -> tuple[tuple[str, int, int], ...]:
    """Every DIAN numbering range printed anywhere in the document (footers may sit on any page)."""
    ranges: list[tuple[str, int, int]] = []
    for page in pages:
        for line in _lines(page.text):
            for match in _DIAN_NUMBERING_RANGE.finditer(line):
                low_prefix, high_prefix = match.group(1).upper(), match.group(3).upper()
                if low_prefix == high_prefix:
                    ranges.append((low_prefix, int(match.group(2)), int(match.group(4))))
            for match in _DIAN_DESDE_HASTA.finditer(line):
                low_prefix, high_prefix = match.group(1).upper(), (match.group(3) or match.group(1)).upper()
                if low_prefix == high_prefix:
                    ranges.append((low_prefix, int(match.group(2)), int(match.group(4))))
    return tuple(dict.fromkeys(ranges))


def _dian_bare_invoice_hits(
    lines: tuple[str, ...],
    ranges: tuple[tuple[str, int, int], ...],
) -> dict[int, tuple[str, ...]]:
    """Bare invoice numbers printed near a sales-invoice heading and inside the DIAN range.

    A number counts only when it has the same prefix as a printed range, its digits fall
    inside ``[from, to]``, and it appears within a few lines below the heading. Range
    endpoints and resolution numbers outside that window are not invoices.
    """
    if not ranges:
        return {}
    hits: dict[int, list[str]] = {}
    for index, line in enumerate(lines):
        if _SALES_INVOICE_HEADING.search(line) is None:
            continue
        for cursor in range(index, min(index + _HEADING_WINDOW_LINES + 1, len(lines))):
            if (
                _DIAN_NUMBERING_RANGE.search(lines[cursor])
                or _DIAN_DESDE_HASTA.search(lines[cursor])
                or _RANGE_ENDPOINT_LINE.search(lines[cursor])
            ):
                continue
            for match in _BARE_PREFIXED_NUMBER.finditer(lines[cursor]):
                prefix, digits = match.group(1).upper(), match.group(2)
                value = int(digits)
                if not any(prefix == low_prefix and low <= value <= high for low_prefix, low, high in ranges):
                    continue
                found = hits.setdefault(cursor, [])
                candidate = f"{prefix}{digits}"
                if candidate not in found:
                    found.append(candidate)
            for match in _BARE_DIGITS_NUMBER.finditer(lines[cursor]):
                digits = match.group(1)
                inside = {prefix for prefix, low, high in ranges if low <= int(digits) <= high}
                if len(inside) != 1:
                    continue
                found = hits.setdefault(cursor, [])
                candidate = f"{next(iter(inside))}{digits}"
                if candidate not in found:
                    found.append(candidate)
    return {cursor: tuple(values) for cursor, values in hits.items()}


def _bare_invoice_hits_by_page(pages: tuple[PageText, ...]) -> dict[int, dict[int, tuple[str, ...]]]:
    """Bare invoice hits per page, matched against the ranges printed anywhere in the document."""
    ranges = _dian_numbering_ranges(pages)
    return {page.page_number: _dian_bare_invoice_hits(_lines(page.text), ranges) for page in pages}


def _invoice_spans(pages: tuple[PageText, ...]) -> tuple[tuple[_Span, ...], bool]:
    if not pages:
        return (), False
    current = _Span(None, pages[0].page_number, pages[0].page_number, False)
    spans: list[_Span] = []
    ambiguous = False
    bare_by_page = _bare_invoice_hits_by_page(pages)
    for page in pages:
        page_lines = _lines(page.text)
        bare_hits = bare_by_page[page.page_number]
        for line_index, line in enumerate(page_lines):
            for invoice in (*_invoice_ids(line), *bare_hits.get(line_index, ())):
                if current.invoice is None:
                    current = replace(current, invoice=invoice)
                elif invoice != current.invoice:
                    if current.saw_final:
                        spans.append(current)
                        current = _Span(invoice, page.page_number, page.page_number, False)
                    else:
                        ambiguous = True
            if _FINAL_TOTAL.search(line):
                current = replace(current, saw_final=True)
        current = replace(current, end_page=page.page_number)
    spans.append(current)
    return tuple(spans), ambiguous


def _invoice_segments(
    pages: tuple[PageText, ...],
    spans: tuple[_Span, ...],
    *,
    ambiguous: bool,
) -> tuple[InvoiceSegment, ...]:
    if not pages:
        return ()
    if ambiguous:
        return (
            InvoiceSegment(
                invoice_number=None,
                start_page=pages[0].page_number,
                end_page=pages[-1].page_number,
                status=SEGMENT_AMBIGUOUS,
            ),
        )
    return tuple(
        InvoiceSegment(
            invoice_number=span.invoice,
            start_page=span.start_page,
            end_page=span.end_page,
            status=SEGMENT_PROPOSED,
        )
        for span in spans
    )


def _table_segments(
    pages: tuple[PageText, ...],
    cut_pages: set[int],
) -> tuple[tuple[TableSegment, ...], bool]:
    tables: list[TableSegment] = []
    blocked = False
    open_segment: TableSegment | None = None
    for page in pages:
        signature = _page_header_signature(page.text)
        if page.page_number in cut_pages and open_segment is not None:
            tables.append(open_segment)
            open_segment = None
        if not signature:
            if open_segment is not None:
                open_segment = replace(open_segment, end_page=page.page_number, continuation=True)
            continue
        if open_segment is None:
            open_segment = TableSegment(page.page_number, page.page_number, signature, False)
            continue
        if signature == open_segment.header_signature:
            open_segment = replace(
                open_segment,
                end_page=page.page_number,
                continuation=page.page_number != open_segment.start_page,
            )
            continue
        blocked = True
        tables.append(open_segment)
        open_segment = TableSegment(page.page_number, page.page_number, signature, False)
    if open_segment is not None:
        tables.append(open_segment)
    return tuple(tables), blocked


def _lines_and_totals(
    pages: tuple[PageText, ...],
) -> tuple[tuple[LineFragment, ...], tuple[TotalComponent, ...]]:
    fragments: list[LineFragment] = []
    totals: list[TotalComponent] = []
    previous_page: int | None = None
    for page in pages:
        line_index = 0
        physical = _lines(page.text)
        cursor = 0
        while cursor < len(physical):
            line = physical[cursor]
            previous = physical[cursor - 1] if cursor > 0 else ""
            following = physical[cursor + 1] if cursor + 1 < len(physical) else ""
            total = _total_component(page.page_number, line)
            if total is not None:
                total, extra_step = _resolve_adjacent_total_amount(total, line, previous, following)
                cursor += extra_step
            if total is not None:
                if total.scope == SCOPE_ADJUSTMENT and not total.amount_text.strip():
                    # Prose / header hits with no amount are noise (e.g. "Responsable de IVA").
                    cursor += 1
                    continue
                totals.append(total)
                cursor += 1
                continue
            if _is_header_line(line) or not line.strip():
                cursor += 1
                continue
            wrapped = previous_page is not None and previous_page != page.page_number
            continuation = wrapped and not re.search(r"\d", line)
            fragments.append(
                LineFragment(
                    page_number=page.page_number,
                    line_index=line_index,
                    raw_text=line.strip(),
                    continuation=bool(continuation),
                )
            )
            line_index += 1
            previous_page = page.page_number
            cursor += 1
    return tuple(fragments), _finalize_totals(tuple(totals))


def _resolve_adjacent_total_amount(
    total: TotalComponent,
    line: str,
    previous: str,
    following: str,
) -> tuple[TotalComponent | None, int]:
    """Attach an adjacent amount line when ``total`` carried none; drop bare trailing headers."""
    from_trailing_only = not total.amount_text and _TOTAL_LINE.match(line) is None
    step = 0
    if not total.amount_text and _AMOUNT_ONLY.fullmatch(following.strip()):
        total = replace(total, amount_text=following.strip())
        step = 1
    elif not total.amount_text and from_trailing_only:
        if _AMOUNT_ONLY.fullmatch(previous.strip()):
            total = replace(total, amount_text=previous.strip())
    elif not total.amount_text and _is_label_only(line):
        prior_amount = _trailing_amount(previous)
        if prior_amount:
            total = replace(total, amount_text=prior_amount)
    if from_trailing_only and not total.amount_text.strip():
        return None, 0
    return total, step


def _total_component(page_number: int, line: str) -> TotalComponent | None:
    """A line-leading total label. The amount is the one printed right after it.

    A printed rate (``IVA 19%``), a colon, ``$``, or ``COP`` may sit between the
    label and the amount. Tax-matrix rows with several money columns after the
    label (base / IVA / total) are rejected so line IVA is not promoted to a
    document total. Mid-line prose such as ``Responsable de IVA`` does not match.
    ``1,124,445.00 TOTAL`` (amount then label) is accepted as a trailing form.
    """
    match = _TOTAL_LINE.match(line)
    if match is not None:
        label = _normalize_total_label(match.group("label"))
        tail = line[match.end() :]
        if _is_tax_matrix_tail(tail):
            return None
        return TotalComponent(
            page_number=page_number,
            label=label,
            scope=_scope(label),
            amount_text=_amount_after(tail),
        )
    trailing = _AMOUNT_THEN_LABEL.search(line)
    if trailing is not None:
        label = _normalize_total_label(trailing.group("label"))
        return TotalComponent(
            page_number=page_number,
            label=label,
            scope=_scope(label),
            amount_text=trailing.group("amount").rstrip(".,"),
        )
    return _trailing_total_component(page_number, line)


def _trailing_total_component(page_number: int, line: str) -> TotalComponent | None:
    """Right-column total label at end of line (with inline or adjacent-line amount)."""
    midline = _TRAILING_LABEL_AMOUNT.search(line)
    if midline is not None:
        tail = midline.group("tail")
        amount_text = "" if _is_tax_matrix_tail(tail) else _amount_after(tail)
        if not amount_text:
            return None
        label = _normalize_total_label(midline.group("label"))
        return TotalComponent(page_number=page_number, label=label, scope=_scope(label), amount_text=amount_text)
    trailing_label = _TRAILING_LABEL_ONLY.search(line)
    if trailing_label is None:
        return None
    label = _normalize_total_label(trailing_label.group("label"))
    return TotalComponent(page_number=page_number, label=label, scope=_scope(label), amount_text="")


def _is_label_only(line: str) -> bool:
    """A total label with nothing after it but punctuation (``SUBTOTAL``, ``TOTAL:``).

    Only then does the amount on the line before belong to it. ``TOTAL Anticipos: 0.00`` names its own
    value, and the amount above it is another row's.
    """
    match = _TOTAL_LINE.match(line)
    return match is not None and re.search(r"[A-Za-z0-9]", line[match.end() :]) is None


def _normalize_total_label(raw: str) -> str:
    label = re.sub(r"\s+", " ", raw).strip().lower()
    return unicodedata.normalize("NFC", label)


def _amount_after(tail: str) -> str:
    lead = _AMOUNT_LEAD.match(tail)
    rest = tail[lead.end() :] if lead else tail
    token = _AMOUNT_TOKEN.match(rest.lstrip())
    if token is None:
        return ""
    text = token.group(0).rstrip(".,")
    if text.isdigit() and len(text) > _MAX_UNGROUPED_DIGITS:
        return ""
    return text


def _trailing_amount(line: str) -> str:
    """Amount at the end of the previous line (``… 1,121,300.00`` then ``SUBTOTAL``)."""
    match = _TRAILING_AMOUNT.search(line.strip())
    if match is None:
        return ""
    text = match.group(1).rstrip(".,")
    if text.isdigit() and len(text) > _MAX_UNGROUPED_DIGITS:
        return ""
    # Prefer lines that are mostly an amount, or end with a clear money token.
    head = line[: match.start()].strip()
    if (
        head
        and not re.search(r"(?i)\b(son|subtotal|total|valor|pago|cancelar)\b|\*{2,}", head)
        and len(re.findall(r"\d", head)) > 6
    ):
        return ""
    return text


def _is_tax_matrix_tail(tail: str) -> bool:
    """True when several money tokens remain after the label (base / IVA / total columns)."""
    lead = _AMOUNT_LEAD.match(tail)
    rest = tail[lead.end() :] if lead else tail
    tokens = _AMOUNT_TOKEN.findall(rest)
    money = [token.rstrip(".,") for token in tokens if token.rstrip(".,")]
    return len(money) >= 2


def _finalize_totals(totals: tuple[TotalComponent, ...]) -> tuple[TotalComponent, ...]:
    """Drop empty adjustments and keep a single IVA when several were printed."""
    kept: list[TotalComponent] = []
    ivas: list[TotalComponent] = []
    for total in totals:
        if total.scope == SCOPE_ADJUSTMENT and not total.amount_text.strip():
            continue
        if total.label == "iva":
            ivas.append(total)
            continue
        kept.append(total)
    if not ivas:
        return tuple(kept)
    # Prefer the last non-empty IVA (footer summary over earlier line/matrix noise).
    non_empty = [item for item in ivas if item.amount_text.strip()]
    return tuple([*kept, (non_empty or ivas)[-1]])


def _scope(label: str) -> str:
    if "valor total" in label or "total a pagar" in label:
        return SCOPE_FINAL_PAYABLE
    if label == "total":
        return SCOPE_FINAL_PAYABLE
    if "página" in label or "pagina" in label:
        return SCOPE_PAGE_SUBTOTAL
    if label.startswith("subtotal") or label == "total bruto":
        return SCOPE_MERCHANDISE_SUBTOTAL
    return SCOPE_ADJUSTMENT


def _is_header_line(line: str) -> bool:
    signature = header_signature(line)
    if not signature:
        return False
    words = re.findall(r"[A-Za-zÁÉÍÓÚÜáéíóúü]+", line)
    return len(words) <= signature.count("|") + 2


def _lines(text: str) -> tuple[str, ...]:
    """Physical lines with OCR cleanup and hyphen/unit wrap merging."""
    return merge_wrapped_receipt_lines(tuple(text.splitlines()))


def _invoice_ids(text: str) -> tuple[str, ...]:
    """Invoice numbers on a ``No`` label, or ``Factura … PREFIX-NUMBER``. Authorization ranges are not invoices."""
    if _RANGE_LINE.search(text):
        return ()
    found: list[str] = []
    for pattern in (
        _LABELED_INVOICE,
        _PREFIXED_INVOICE,
        _PREFIXED_INVOICE_COMPACT,
        _NUMERO_FACTURA,
        _NRO_DOC,
        _VENTA_NO,
    ):
        for match in pattern.finditer(text):
            prefix = (match.group(1) or "").upper()
            digits = match.group(2)
            normalized = f"{prefix}{digits}".upper()
            if normalized and normalized not in found:
                found.append(normalized)
    return tuple(found)


def _span_numbers(pages: tuple[PageText, ...]) -> tuple[str, ...]:
    found: list[str] = []
    bare_by_page = _bare_invoice_hits_by_page(pages)
    for page in pages:
        page_lines = _lines(page.text)
        bare_hits = bare_by_page[page.page_number]
        for line_index, line in enumerate(page_lines):
            for invoice in (*_invoice_ids(line), *bare_hits.get(line_index, ())):
                if invoice not in found:
                    found.append(invoice)
    return tuple(found)
