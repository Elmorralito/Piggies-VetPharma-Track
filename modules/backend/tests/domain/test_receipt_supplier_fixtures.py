"""The four supplied supplier PDFs must yield a reviewable invoice, not a false split."""

from __future__ import annotations

from pathlib import Path

import pytest

from piggies_vetpharma_track.application.ports.receipt_ocr import UnavailableReceiptOcr
from piggies_vetpharma_track.application.use_cases.extract_receipt_document import extract_document
from piggies_vetpharma_track.domain.receipt_intelligence.assembly import SEGMENT_BOUNDARY_AMBIGUOUS
from piggies_vetpharma_track.infrastructure.pdf.receipt_pages import PypdfReceiptPageReader

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "receipts"
_READER = PypdfReceiptPageReader()


def _extract(name: str):
    pdf = (_FIXTURES / name).read_bytes()
    return extract_document(pdf, UnavailableReceiptOcr(), _READER)


@pytest.mark.parametrize(
    ("filename", "invoice", "needle"),
    [
        ("Medicamentos_1_-_Bioaditivos.pdf", "BIO19997", "FORCERIS"),
        ("Medicamentos_7_-_Bioaditivos.pdf", "BIO20267", "FORCERIS"),
        ("Medicamentos_2_-_Ivanagro.pdf", "FERI1886814", "LOTE"),
        ("Medicamentos_3_-_Ivanagro.pdf", "FERI1887273", "LOTE"),
        ("Medicamentos_1_-_Colanta.pdf", "520A45090", "CIRCUMVENT"),
        ("Medicamentos_8_-_Ivanagro.pdf", "FERI1893386", "Circumvent"),
        ("Medicamentos_10_-_Ivanagro.pdf", "FERI1894857", "Piggyfast"),
    ],
)
def test_supplier_pdf_keeps_one_invoice_and_line_text(filename: str, invoice: str, needle: str) -> None:
    result = _extract(filename)
    assert result.input_method == "embedded_text"
    assert result.invoice_numbers == (invoice,)
    assert SEGMENT_BOUNDARY_AMBIGUOUS not in result.blocking_codes
    assert result.submission_blocked is False
    assert any(needle in line.raw_text for line in result.lines)
    payable = [total.amount_text for total in result.totals if total.scope == "final_payable"]
    assert payable
    assert any(character.isdigit() for character in "".join(payable))
