"""Invoice-number detection for Colombian electronic-invoice OCR variants."""

from __future__ import annotations

from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    INVOICE_NUMBER_MISSING,
    PageText,
    _invoice_ids,
    assemble,
    refresh_assembly_gates,
)


def test_invoice_ids_accept_factura_prefix_without_hyphen() -> None:
    assert _invoice_ids("Factura Electronica de Venta FE123456") == ("FE123456",)
    assert _invoice_ids("Factura Electrónica de Venta FE-98765") == ("FE98765",)


def test_invoice_ids_accept_ocr_dashed_prefix_filler() -> None:
    # Ivanagro-style OCR: dashed filler between prefix and digits.
    assert _invoice_ids("FACTURA ELECTRONICA DE VENTA No: FERI---- 1876663") == ("FERI1876663",)
    assert _invoice_ids("FACTURA ELECTRONICA DE VENTA No: FERI----1876663") == ("FERI1876663",)
    assert _invoice_ids("Factura Electronica de Venta FERI---- 1876663") == ("FERI1876663",)


def test_invoice_ids_reject_long_word_before_digits_without_hyphen() -> None:
    # Must not treat "Resolucion 187640" as an invoice id after Factura …
    assert _invoice_ids("Factura Electronica de Venta Resolucion 187640") == ()


def test_invoice_ids_accept_numero_de_factura() -> None:
    assert _invoice_ids("Número de Factura: FV-445566") == ("FV445566",)
    assert _invoice_ids("Nro Factura 778899") == ("778899",)


def test_assemble_finds_invoice_without_hyphen() -> None:
    result = assemble(
        (
            PageText(
                page_number=1,
                text="Factura Electronica de Venta FE123456\nALCOHOL BLLA\nValor total 100.00",
            ),
        )
    )
    assert "FE123456" in result.invoice_numbers
    assert "INVOICE_NUMBER_MISSING" not in result.blocking_codes


def test_refresh_assembly_gates_clears_stale_invoice_missing() -> None:
    text = "Factura Electronica de Venta FE123456\nALCOHOL BLLA\nValor total 100.00"
    refreshed = refresh_assembly_gates(
        pages=((1, text, "embedded_text"),),
        prior_codes=(INVOICE_NUMBER_MISSING,),
        prior_invoice_numbers=(),
    )
    assert refreshed.changed is True
    assert refreshed.submission_blocked is False
    assert INVOICE_NUMBER_MISSING not in refreshed.blocking_codes
    assert refreshed.invoice_numbers == ("FE123456",)


def test_refresh_assembly_gates_keeps_ocr_required_block() -> None:
    refreshed = refresh_assembly_gates(
        pages=((1, "thin", "ocr_required"),),
        prior_codes=(INVOICE_NUMBER_MISSING,),
        prior_invoice_numbers=(),
    )
    assert refreshed.submission_blocked is True
    assert "TEXT_NOT_EXTRACTED" in refreshed.blocking_codes
