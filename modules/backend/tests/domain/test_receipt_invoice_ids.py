"""Invoice-number detection for Colombian electronic-invoice OCR variants."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    INVOICE_NUMBER_MISSING,
    PageText,
    _invoice_ids,
    assemble,
    refresh_assembly_gates,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Factura Electronica de Venta FE123456", ("FE123456",)),
        ("FACTURA ELECTRONICA DE VENTA No: FERI---- 1876663", ("FERI1876663",)),
        ("Número de Factura: FV-445566", ("FV445566",)),
        ("Factura Electronica de Venta Resolucion 187640", ()),
    ],
)
def test_invoice_id_prefix_shapes(text: str, expected: tuple[str, ...]) -> None:
    assert _invoice_ids(text) == expected


def test_assemble_and_refresh_invoice_gates() -> None:
    text = "Factura Electronica de Venta FE123456\nALCOHOL BLLA\nValor total 100.00"
    result = assemble((PageText(page_number=1, text=text),))
    assert "FE123456" in result.invoice_numbers
    assert "INVOICE_NUMBER_MISSING" not in result.blocking_codes

    refreshed = refresh_assembly_gates(
        pages=((1, text, "embedded_text"),),
        prior_codes=(INVOICE_NUMBER_MISSING,),
        prior_invoice_numbers=(),
    )
    assert refreshed.changed is True
    assert refreshed.submission_blocked is False
    assert refreshed.invoice_numbers == ("FE123456",)

    blocked = refresh_assembly_gates(
        pages=((1, "thin", "ocr_required"),),
        prior_codes=(INVOICE_NUMBER_MISSING,),
        prior_invoice_numbers=(),
    )
    assert blocked.submission_blocked is True
    assert "TEXT_NOT_EXTRACTED" in blocked.blocking_codes

    # Operator / previously stored number is kept when the detector still finds none.
    kept = refresh_assembly_gates(
        pages=((1, "thin product lines only", "embedded_text"),),
        prior_codes=(INVOICE_NUMBER_MISSING,),
        prior_invoice_numbers=("FV998877",),
    )
    assert kept.invoice_numbers == ("FV998877",)
    assert "INVOICE_NUMBER_MISSING" not in kept.blocking_codes
    assert kept.submission_blocked is False
