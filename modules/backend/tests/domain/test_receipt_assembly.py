"""Generic receipt assembly. No stock and no child imports."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.application.ports.receipt_ocr import UnavailableReceiptOcr
from piggies_vetpharma_track.application.use_cases.extract_receipt_document import extract_document
from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    INVOICE_NUMBER_MISSING,
    PAGE_OWNERSHIP_UNRESOLVED,
    SEGMENT_BOUNDARY_AMBIGUOUS,
    TABLE_BOUNDARY_AMBIGUOUS,
    TEXT_NOT_EXTRACTED,
    PageText,
    assemble,
    assert_submission_allowed,
)
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptSubmissionBlockedError
from piggies_vetpharma_track.domain.receipt_intelligence.text_extract import METHOD_OCR_REQUIRED
from piggies_vetpharma_track.infrastructure.pdf.receipt_pages import PypdfReceiptPageReader
from support.receipt_pdf_fixture import pdf_pages

_READER = PypdfReceiptPageReader()

_HEADER = "CODIGO DESCRIPCION CANT"
_INVOICE = f"FACTURA No BIO 19997\n{_HEADER}\nWidget 2\nValor total 100"


def test_single_invoice_stays_one_proposed_segment() -> None:
    result = assemble((PageText(1, _INVOICE),))
    assert result.blocking_codes == ()
    assert result.submission_blocked is False
    assert result.invoice_numbers == ("BIO19997",)
    assert result.invoice_segments[0].status == "proposed"
    assert result.invoice_segments[0].invoice_number == "BIO19997"
    assert result.totals[0].scope == "final_payable"
    assert result.totals[0].amount_text == "100"
    assert any(line.raw_text == "Widget 2" and not line.continuation for line in result.line_fragments)
    assert_submission_allowed(result.blocking_codes)


def test_page_break_continues_the_same_invoice_and_table() -> None:
    result = assemble(
        (
            PageText(1, f"FACTURA No BIO 19997\n{_HEADER}\nWidget"),
            PageText(2, f"{_HEADER}\ncontinued description"),
        )
    )
    assert result.blocking_codes == ()
    assert len(result.invoice_segments) == 1
    assert result.invoice_segments[0].end_page == 2
    assert result.table_segments[0].continuation is True
    assert result.table_segments[0].end_page == 2
    continued = [line for line in result.line_fragments if line.continuation]
    assert continued[0].raw_text == "continued description"


def test_new_invoice_without_a_prior_total_is_ambiguous_and_not_split() -> None:
    result = assemble(
        (
            PageText(1, "FACTURA No BIO 19997\nWidget 2"),
            PageText(2, "FACTURA No FERI 1889033\nOther item 1"),
        )
    )
    assert SEGMENT_BOUNDARY_AMBIGUOUS in result.blocking_codes
    assert result.submission_blocked is True
    assert len(result.invoice_segments) == 1
    assert result.invoice_segments[0].status == "ambiguous"
    assert result.invoice_segments[0].invoice_number is None
    assert result.invoice_segments[0].end_page == 2
    assert result.invoice_numbers == ("BIO19997", "FERI1889033")
    with pytest.raises(ReceiptSubmissionBlockedError):
        assert_submission_allowed(result.blocking_codes)


def test_final_total_allows_a_second_proposed_invoice() -> None:
    result = assemble(
        (
            PageText(1, "FACTURA No BIO 19997\nValor total 10"),
            PageText(2, "FACTURA No FERI 1889033\nWidget 1"),
        )
    )
    assert SEGMENT_BOUNDARY_AMBIGUOUS not in result.blocking_codes
    assert [segment.invoice_number for segment in result.invoice_segments] == ["BIO19997", "FERI1889033"]
    assert result.invoice_segments[0].end_page == 1
    assert result.invoice_segments[1].start_page == 2


def test_conflicting_table_header_blocks() -> None:
    result = assemble(
        (
            PageText(1, "CODIGO DESCRIPCION\nWidget 2"),
            PageText(2, "CANT VALOR\nOther 1"),
        )
    )
    assert TABLE_BOUNDARY_AMBIGUOUS in result.blocking_codes
    assert result.submission_blocked is True


def test_unresolved_page_ownership_blocks() -> None:
    result = assemble((PageText(1, _INVOICE),), page_ownership_unresolved=True)
    assert result.blocking_codes == (PAGE_OWNERSHIP_UNRESOLVED,)
    assert result.submission_blocked is True


def test_embedded_text_round_trip() -> None:
    extracted = _READER.read_pages(pdf_pages([_INVOICE, f"{_HEADER}\ncontinued description"]))
    assert extracted.page_ownership_unresolved is False
    assert "BIO 19997" in extracted.pages[0].text or "BIO19997" in extracted.pages[0].text.replace(" ", "")
    assert "No BIO 19997" in extracted.pages[0].text or "No. BIO 19997" in extracted.pages[0].text
    assert extracted.pages[0].input_method == "embedded_text"
    assembled = assemble(
        tuple(PageText(page.page_number, page.text) for page in extracted.pages),
        page_ownership_unresolved=extracted.page_ownership_unresolved,
    )
    assert assembled.invoice_numbers == ("BIO19997",)
    assert assembled.table_segments[0].continuation is True


def test_authorization_range_is_not_a_second_invoice() -> None:
    page = "\n".join(
        (
            "Rango autorizado de FERI1850001 a",
            "FERI2000000. A partir de 2026-01-17",
            "FACTURA ELECTRÓNICA DE VENTA No: FERI1886814",
            "CODIGO DESCRIPCION CANT",
            "LOTE: 26060258 CANT: 2 VENC: 16/06/2027",
            "Valor total",
            "322.009",
        )
    )
    result = assemble((PageText(1, page),))
    assert result.invoice_numbers == ("FERI1886814",)
    assert SEGMENT_BOUNDARY_AMBIGUOUS not in result.blocking_codes
    assert result.submission_blocked is False
    payable = [total for total in result.totals if total.scope == "final_payable"]
    assert payable[0].amount_text == "322.009"


def test_thin_text_is_ocr_required_until_a_port_fills_it() -> None:
    extracted = _READER.read_pages(pdf_pages(["x"]))
    assert extracted.pages[0].input_method == METHOD_OCR_REQUIRED
    pending = extract_document(pdf_pages(["x"]), UnavailableReceiptOcr(), _READER)
    assert pending.input_method == METHOD_OCR_REQUIRED
    assert pending.submission_blocked is True
    assert TEXT_NOT_EXTRACTED in pending.blocking_codes

    class FakeOcr:
        def read_page(self, *, page_number: int, pdf: bytes) -> str:
            del page_number, pdf
            return _INVOICE

    filled = extract_document(pdf_pages(["x"]), FakeOcr(), _READER)
    assert filled.input_method == "ocr"
    assert filled.invoice_numbers == ("BIO19997",)
    assert filled.submission_blocked is False


def test_prefixed_invoice_number_after_factura_is_read() -> None:
    page = "\n".join(
        (
            "Factura Electrónica de Venta 520A-45090",
            "Resolución DIAN No 18764088927230 consecutivo del 520A 1 al 50000",
            "Valor total COP 897.340",
            "520A-45090",
        )
    )
    result = assemble((PageText(1, page),))
    assert result.invoice_numbers == ("520A45090",)
    assert result.submission_blocked is False


def test_total_label_must_be_a_whole_word_with_its_own_amount() -> None:
    page = "\n".join(
        (
            "FACTURA No BIO 19997",
            "COOPERATIVA COLANTA",
            "Responsable de IVA - Actividad Económica 4645 Comercio",
            "normas relativas a la letra de cambio (Ley 1231 de 2008)",
            "IVA 19% 0 Descuentos 0",
            "IVA 5 % 0 Total Bruto Factura 897.340",
            "IMPRESOR NIT: 980319193",
            "Valor total COP 897.340",
        )
    )
    result = assemble((PageText(1, page),))
    found = [(total.label, total.amount_text) for total in result.totals]
    assert found == [("iva", ""), ("iva", "0"), ("iva", "0"), ("valor total", "897.340")]
    kept = {line.raw_text for line in result.line_fragments}
    assert "COOPERATIVA COLANTA" in kept
    assert "normas relativas a la letra de cambio (Ley 1231 de 2008)" in kept


def test_missing_invoice_number_blocks() -> None:
    result = assemble((PageText(1, f"{_HEADER}\nWidget 2\nValor total 10"),))
    assert INVOICE_NUMBER_MISSING in result.blocking_codes
    assert result.submission_blocked is True
