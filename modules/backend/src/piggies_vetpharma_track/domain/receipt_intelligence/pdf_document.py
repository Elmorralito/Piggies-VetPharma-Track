"""PDF intake checks for receipt evidence. Signature and structure only — no OCR."""

from __future__ import annotations

import posixpath
import re

from piggies_vetpharma_track.domain.procurement.attachment import CONTENT_TYPE_PDF, sniff_content_type
from piggies_vetpharma_track.domain.receipt_intelligence.errors import InvalidReceiptPdfError

MAX_RECEIPT_PDF_BYTES = 10 * 1024 * 1024
MAX_RECEIPT_PDF_PAGES = 40
MAX_RECEIPT_FILENAME_LENGTH = 255

_PAGE_OBJECT = re.compile(rb"/Type\s*/Page(?!s)")


def normalize_receipt_filename(filename: str) -> str:
    """Strip path components and control characters from a client filename."""
    base = posixpath.basename(filename.replace("\\", "/"))
    cleaned = "".join(char for char in base if char.isprintable()).strip()
    if not cleaned:
        raise InvalidReceiptPdfError("Receipt filename is required")
    return cleaned[-MAX_RECEIPT_FILENAME_LENGTH:]


def count_pdf_pages(data: bytes) -> int:
    """Count page objects. ``/Type /Pages`` (the page tree) is not a page."""
    return len(_PAGE_OBJECT.findall(data))


def validate_receipt_pdf(*, filename: str, data: bytes) -> tuple[str, int]:
    """Return ``(normalized_filename, page_count)`` or raise ``InvalidReceiptPdfError``."""
    name = normalize_receipt_filename(filename)
    if not data:
        raise InvalidReceiptPdfError("Receipt PDF is empty")
    if len(data) > MAX_RECEIPT_PDF_BYTES:
        raise InvalidReceiptPdfError(
            "Receipt PDF exceeds the size limit",
            details={"max_bytes": MAX_RECEIPT_PDF_BYTES, "size_bytes": len(data)},
        )
    if sniff_content_type(data) != CONTENT_TYPE_PDF:
        raise InvalidReceiptPdfError("Receipt document must be a PDF")
    if b"%%EOF" not in data:
        raise InvalidReceiptPdfError("Receipt PDF is not readable")
    pages = count_pdf_pages(data)
    if pages < 1:
        raise InvalidReceiptPdfError("Receipt PDF has no readable pages")
    if pages > MAX_RECEIPT_PDF_PAGES:
        raise InvalidReceiptPdfError(
            "Receipt PDF exceeds the page limit",
            details={"max_pages": MAX_RECEIPT_PDF_PAGES, "page_count": pages},
        )
    return name, pages
