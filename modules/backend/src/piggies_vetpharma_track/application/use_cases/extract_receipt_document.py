"""Turn PDF bytes into review evidence. Does not write stock or create child imports."""

from __future__ import annotations

from typing import Protocol

from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    CompletedExtraction,
    InvoiceSegmentWrite,
    LineFragmentWrite,
    PageArtifactWrite,
    TableSegmentWrite,
    TotalComponentWrite,
)
from piggies_vetpharma_track.application.ports.receipt_ocr import ReceiptPageOcr
from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    TEXT_NOT_EXTRACTED,
    PageText,
    assemble,
)
from piggies_vetpharma_track.domain.receipt_intelligence.text_extract import (
    METHOD_EMBEDDED_TEXT,
    METHOD_OCR_REQUIRED,
    TextExtraction,
    alphanumeric_count,
)

ENGINE_VERSION = "ri-extract-4"
METHOD_OCR = "ocr"
METHOD_MIXED = "mixed"


class ReceiptPageReader(Protocol):
    """Structural reader. Infrastructure supplies the pypdf adapter."""

    def read_pages(self, pdf: bytes) -> TextExtraction:
        """Return positioned text for each page."""


def extract_document(
    pdf: bytes,
    ocr: ReceiptPageOcr,
    reader: ReceiptPageReader,
) -> CompletedExtraction:
    """Read embedded text, fill thin pages from ``ocr``, and assemble invoices.

    A page that stays thin, or a document with no labeled invoice number, is
    blocked. The worker stores the evidence and leaves the import in
    ``needs_review``. It does not post stock.
    """
    raw = reader.read_pages(pdf)
    pages: list[PageText] = []
    artifacts: list[PageArtifactWrite] = []
    for page in raw.pages:
        text = page.text
        method = page.input_method
        if method == METHOD_OCR_REQUIRED:
            replacement = ocr.read_page(page_number=page.page_number, pdf=pdf)
            if replacement is not None and alphanumeric_count(replacement) >= 12:
                text = replacement
                method = METHOD_OCR
        pages.append(PageText(page.page_number, text))
        artifacts.append(
            PageArtifactWrite(
                page_number=page.page_number,
                input_method=method,
                extracted_text=text,
                tokens=tuple((token.text, token.x, token.y) for token in page.tokens),
            )
        )
    assembled = assemble(pages, page_ownership_unresolved=raw.page_ownership_unresolved)
    blocking = list(assembled.blocking_codes)
    if any(artifact.input_method == METHOD_OCR_REQUIRED for artifact in artifacts):
        blocking.append(TEXT_NOT_EXTRACTED)
    codes = tuple(dict.fromkeys(blocking))
    return CompletedExtraction(
        engine_version=ENGINE_VERSION,
        input_method=_rollup(tuple(artifact.input_method for artifact in artifacts)),
        blocking_codes=codes,
        submission_blocked=any(code == TEXT_NOT_EXTRACTED for code in codes) or assembled.submission_blocked,
        invoice_numbers=assembled.invoice_numbers,
        pages=tuple(artifacts),
        invoices=tuple(
            InvoiceSegmentWrite(
                invoice_number=segment.invoice_number,
                start_page=segment.start_page,
                end_page=segment.end_page,
                status=segment.status,
            )
            for segment in assembled.invoice_segments
        ),
        tables=tuple(
            TableSegmentWrite(
                start_page=segment.start_page,
                end_page=segment.end_page,
                header_signature=segment.header_signature,
                continuation=segment.continuation,
            )
            for segment in assembled.table_segments
        ),
        lines=tuple(
            LineFragmentWrite(
                page_number=line.page_number,
                line_index=line.line_index,
                raw_text=line.raw_text,
                continuation=line.continuation,
            )
            for line in assembled.line_fragments
        ),
        totals=tuple(
            TotalComponentWrite(
                page_number=total.page_number,
                label=total.label,
                scope=total.scope,
                amount_text=total.amount_text,
            )
            for total in assembled.totals
        ),
    )


def _rollup(methods: tuple[str, ...]) -> str:
    if not methods or METHOD_OCR_REQUIRED in methods:
        return METHOD_OCR_REQUIRED
    kinds = set(methods)
    if kinds == {METHOD_EMBEDDED_TEXT}:
        return METHOD_EMBEDDED_TEXT
    if kinds == {METHOD_OCR}:
        return METHOD_OCR
    return METHOD_MIXED
