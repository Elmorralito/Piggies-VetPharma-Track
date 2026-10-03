"""Embedded PDF text with positions. pypdf stays in infrastructure."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from piggies_vetpharma_track.domain.receipt_intelligence.errors import InvalidReceiptPdfError
from piggies_vetpharma_track.domain.receipt_intelligence.text_extract import (
    ExtractedPage,
    TextExtraction,
    TextToken,
    method_for,
    visual_lines,
)


class PypdfReceiptPageReader:
    """Read each page's text runs. Does not OCR and does not write stock."""

    def read_pages(self, pdf: bytes) -> TextExtraction:
        """Return one ``ExtractedPage`` per page pypdf can open."""
        try:
            reader = PdfReader(BytesIO(pdf))
        except PdfReadError as exc:
            raise InvalidReceiptPdfError("Receipt PDF is not readable") from exc
        if reader.is_encrypted:
            raise InvalidReceiptPdfError("Receipt PDF is not readable")
        pages = tuple(_page(number, page) for number, page in enumerate(reader.pages, start=1))
        if not pages:
            raise InvalidReceiptPdfError("Receipt PDF has no readable pages")
        return TextExtraction(pages=pages, page_ownership_unresolved=False)


def _page(number: int, page: Any) -> ExtractedPage:
    tokens: list[TextToken] = []

    def visitor(text: str, cm: object, tm: list[float], font_dict: object, font_size: float) -> None:
        del cm, font_dict, font_size
        if text and text.strip():
            tokens.append(TextToken(text.strip(), float(tm[4]), float(tm[5])))

    page.extract_text(visitor_text=visitor)
    if not tokens:
        plain = page.extract_text() or ""
        y_position = 800.0
        for line in plain.splitlines():
            if line.strip():
                tokens.append(TextToken(line.strip(), 0.0, y_position))
                y_position -= 12.0
    text = "\n".join(visual_lines(tokens))
    return ExtractedPage(
        page_number=number,
        text=text,
        input_method=method_for(text),
        tokens=tuple(tokens),
    )
