"""Document-total assembly: start-anchored labels, matrix reject, prior-line amounts."""

from __future__ import annotations

from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    SCOPE_ADJUSTMENT,
    SCOPE_FINAL_PAYABLE,
    SCOPE_MERCHANDISE_SUBTOTAL,
    PageText,
    assemble,
)


def _by_label(result_totals: tuple, label: str) -> list:
    return [total for total in result_totals if total.label == label]


def test_el_rebano_footer_keeps_printed_iva_not_full_rate() -> None:
    """Biologics at 0% + NEVERA at 19% → footer IVA 3,144.50 must stay (not ~213k)."""
    text = """
FACTURA ELECTRONICA DE VENTA No: FERI---- 1876663
RESPONSABLE DE IVA - NO SOMOS GRANDES CONTRIBUYENTES
servicioalcliente@ivanagro.com SOMOS AGENTES DE RETENCIÓN DE IVA AL REGIMEN SIMPLE
# CODIGO DESCRIPCIÓN CANTIDAD DESC% VALOR UNITARIO IVA TOTAL
05-26-58-0018  1  0  191  16.550 16.550 NEVERA ICOPOR X 10 LITROS- UNIDAD
2 09-12-81-0003 CIRCUMVENT PCV M INY FCO X 100 ML (50 DOSIS)- UNIDAD 5 0 220.950 0 1.104.750
SON:UN MILLÓN CIENTO VEINTICUATRO MIL CUATROCIENTOS CUARENTA Y CINCO PESOS ******** 1,121,300.00
SUBTOTAL
DESC %0.00 0.00
RETEFUENTE 0.00
IVA 3,144.50
FACTURA POR MANDATO IVANAGRO S.A.
1,124,445.00
TOTAL
% BASE IVA TOTAL
0 1.104.750 0 1.104.750 Productos con cadena frio
19 16.550 3.145 19.695
"""
    result = assemble((PageText(page_number=1, text=text),))
    ivas = _by_label(result.totals, "iva")
    assert len(ivas) == 1
    assert ivas[0].amount_text == "3,144.50"
    assert ivas[0].scope == SCOPE_ADJUSTMENT

    subtotals = _by_label(result.totals, "subtotal")
    assert len(subtotals) == 1
    assert subtotals[0].amount_text == "1,121,300.00"
    assert subtotals[0].scope == SCOPE_MERCHANDISE_SUBTOTAL

    finals = _by_label(result.totals, "total")
    assert len(finals) == 1
    assert finals[0].amount_text == "1,124,445.00"
    assert finals[0].scope == SCOPE_FINAL_PAYABLE


def test_prose_and_header_iva_are_not_document_totals() -> None:
    text = """
Factura Electronica de Venta FE123456
RESPONSABLE DE IVA - Actividad 4645
# CODIGO DESCRIPCION CANTIDAD VALOR UNITARIO IVA TOTAL
ALCOHOL BLLA 1 100.00
Valor total 100.00
"""
    result = assemble((PageText(page_number=1, text=text),))
    assert _by_label(result.totals, "iva") == []
    finals = [total for total in result.totals if total.scope == SCOPE_FINAL_PAYABLE]
    assert len(finals) == 1
    assert finals[0].amount_text == "100.00"


def test_tax_matrix_row_is_not_promoted_to_iva_total() -> None:
    text = """
Factura Electronica de Venta FE999001
CODIGO DESCRIPCION CANTIDAD
ALCOHOL 1 50.00
IVA 16.550 3.145 19.695
IVA 3,144.50
Valor total 53.00
"""
    result = assemble((PageText(page_number=1, text=text),))
    ivas = _by_label(result.totals, "iva")
    assert len(ivas) == 1
    assert ivas[0].amount_text == "3,144.50"


def test_following_line_amount_still_attaches() -> None:
    text = """
Factura Electronica de Venta FE111222
ITEM A 1 10.00
Subtotal
1,000.00
IVA
190.00
Valor total
1,190.00
"""
    result = assemble((PageText(page_number=1, text=text),))
    assert _by_label(result.totals, "subtotal")[0].amount_text == "1,000.00"
    assert _by_label(result.totals, "iva")[0].amount_text == "190.00"
    finals = [total for total in result.totals if total.scope == SCOPE_FINAL_PAYABLE]
    assert finals[0].amount_text == "1,190.00"


def test_does_not_invent_flat_nineteen_percent_iva() -> None:
    """When OCR prints a footer IVA, assembly must not replace it with subtotal×19%."""
    text = """
Factura Electronica de Venta FE555666
SON: **** 1,121,300.00
SUBTOTAL
IVA 3,144.50
1,124,445.00
TOTAL
"""
    result = assemble((PageText(page_number=1, text=text),))
    iva = _by_label(result.totals, "iva")[0]
    assert iva.amount_text == "3,144.50"
    # Flat 19% on merchandise would be ~213,047 — must not appear.
    assert "213" not in iva.amount_text
    assert all(total.amount_text != "213,047.00" for total in result.totals)


def test_ivanagro_midline_footer_with_discount_and_retefuente() -> None:
    """Right-column SUBTOTAL/DESC/RETEFUENTE/TOTAL sharing y-rows with left-column prose all extract."""
    text = """
FACTURA ELECTRONICA DE VENTA No: 1857300
DESDE FERI 1850001 HASTA 2000000
# CODIGO DESCRIPCIÓN CANTIDAD DESC% VALOR UNITARIO IVA TOTAL
5 09-12-20-0007 PORCILIS GLASSER INY FCO X 50 ML 7 0 78.750 0 551.250
SON:UN MILLÓN SETECIENTOS TRES MIL VEINTINUEVE PESOS ******** SUBTOTAL 1,817,050.00
OBSERVACIONES: RECLAMAN A LAS 4:00PM. DESC %5.00 90,852.50
AUTORIZACION NUMERACION FACTURACION RETEFUENTE 43,154.94
IVA 19,986.58
FACTURA POR MANDATO IVANAGRO S.A. TOTAL 1,703,029.00
"""
    result = assemble((PageText(page_number=1, text=text),))

    assert _by_label(result.totals, "subtotal")[0].amount_text == "1,817,050.00"
    assert _by_label(result.totals, "desc")[0].amount_text == "90,852.50"
    assert _by_label(result.totals, "retefuente")[0].amount_text == "43,154.94"
    assert _by_label(result.totals, "iva")[0].amount_text == "19,986.58"
    finals = _by_label(result.totals, "total")
    assert len(finals) == 1
    assert finals[0].amount_text == "1,703,029.00"
    assert finals[0].scope == SCOPE_FINAL_PAYABLE


def test_trailing_total_attaches_prior_amount_and_extracts_venta_and_amer_ids() -> None:
    """Trailing ``TOTAL`` attaches prior-line amount; ``VENTA No.`` and ``AMER`` IDs extract."""
    amer_text = """
FACTURA ELECTRONICA
CUNDINAMARCA AMER15600
DESDE AMER15468 HASTA AMER20000
1,703,029.00
RUTA: TRANSPORTADOR: GUIA: TOTAL
"""
    amer_result = assemble((PageText(page_number=1, text=amer_text),))
    assert amer_result.invoice_numbers == ("AMER15600",)
    finals = _by_label(amer_result.totals, "total")
    assert len(finals) == 1
    assert finals[0].amount_text == "1,703,029.00"

    agralba_result = assemble((PageText(page_number=1, text="VENTA No. 3 - 87984\nValor total 100.00"),))
    assert agralba_result.invoice_numbers == ("387984",)

    agropic_result = assemble(
        (
            PageText(
                page_number=1,
                text="FACTURA ELECTRONICA\nFE14094\ndesde: FE10001 hasta: FE15000\nValor total 82,300",
            ),
        )
    )
    assert agropic_result.invoice_numbers == ("FE14094",)
