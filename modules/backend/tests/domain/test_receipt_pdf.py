"""PDF evidence checks for receipt intake."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.receipt_intelligence.errors import InvalidReceiptPdfError
from piggies_vetpharma_track.domain.receipt_intelligence.pdf_document import (
    MAX_RECEIPT_PDF_BYTES,
    MAX_RECEIPT_PDF_PAGES,
    count_pdf_pages,
    normalize_receipt_filename,
    validate_receipt_pdf,
)

ONE_PAGE_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >> endobj\n"
    b"trailer << /Root 1 0 R >>\n"
    b"%%EOF\n"
)


def test_one_page_pdf_is_accepted() -> None:
    name, pages = validate_receipt_pdf(filename="C:\\fakepath\\BIO 19997.pdf", data=ONE_PAGE_PDF)
    assert name == "BIO 19997.pdf"
    assert pages == 1
    assert count_pdf_pages(ONE_PAGE_PDF) == 1


def test_page_tree_is_not_counted_as_a_page() -> None:
    assert b"/Type /Pages" in ONE_PAGE_PDF
    assert count_pdf_pages(ONE_PAGE_PDF) == 1


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"%PDF-1.4\nno pages and no eof",
        b"\x89PNG\r\n\x1a\n%%EOF",
        b"%PDF-1.4\n%%EOF\n",
    ],
)
def test_rejects_unreadable_or_non_pdf(data: bytes) -> None:
    with pytest.raises(InvalidReceiptPdfError):
        validate_receipt_pdf(filename="invoice.pdf", data=data)


def test_rejects_over_page_limit() -> None:
    pages = b"\n".join([b"/Type /Page"] * (MAX_RECEIPT_PDF_PAGES + 1))
    data = b"%PDF-1.4\n" + pages + b"\n%%EOF\n"
    with pytest.raises(InvalidReceiptPdfError) as raised:
        validate_receipt_pdf(filename="many.pdf", data=data)
    assert raised.value.details["page_count"] == MAX_RECEIPT_PDF_PAGES + 1


def test_rejects_over_size_limit() -> None:
    data = ONE_PAGE_PDF + (b" " * (MAX_RECEIPT_PDF_BYTES + 1))
    with pytest.raises(InvalidReceiptPdfError):
        validate_receipt_pdf(filename="big.pdf", data=data)


@pytest.mark.parametrize("name", ["", "   ", "dir/", "\x01\x02"])
def test_filename_required(name: str) -> None:
    with pytest.raises(InvalidReceiptPdfError):
        normalize_receipt_filename(name)
