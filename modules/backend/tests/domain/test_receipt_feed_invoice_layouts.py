"""Feed-supplier invoice layouts (Jasper/CEN-Financiero ``E######`` and Odoo ``FE######``).

Fixtures are the exact physical lines production extraction produced for the sample
receipts. The PDFs are not committed. Each row is checked against the printed totals.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    INVOICE_NUMBER_MISSING,
    PageText,
    assemble,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    parse_invoice_date,
    parse_merchandise,
)

JASPER_E678191_ROWS = (
    "031557 1. [031557] PREINICIADOR FASE 0 ESPECIAL 7.0 94 190.355,24 0,0 IVA 5,0 66.624,33 1.332.486,67 PDO",
    "031559 2. [031559] PREINICIADOR FASE 2 ESPECIAL 50.0 94 102.558,10 0,0 IVA 5,0 256.395,24 5.127.904,76 PDO",
    "031566 3. [031566] GESTACION REEMPLAZO ESPECIAL 8.0 94 74.182,86 0,0 IVA 5,0 29.673,14 593.462,86 PDO",
    "100000041 4. [031567] GESTACION ADULTAS ESPECIAL 50.0 94 71.553,33 0,0 IVA 5,0 178.883,33 3.577.666,67 PDO",
    "031569 5. [031569] CERDAS LACTANCIA PRIMERIZAS 20.0 94 87.644,76 0,0 IVA 5,0 87.644,76 1.752.895,24 ESPECIAL",
)

JASPER_E713953_ROWS = (
    "100000041 1. [031567] GESTACIÓN ADULTAS ESPECIAL 55.0 94 71.553,33 0,0 IVA 5,0 196.771,67 3.935.433,33 PDO",
    "031569 2. [031569] CERDAS LACTANCIA PRIMERIZAS 60.0 94 87.644,76 0,0 IVA 5,0 262.934,29 5.258.685,71 ESPECIAL",
    "033594 3. [033594] LECHON PDO MDO 140 20.0 94 104.802,86 0,0 IVA 5,0 104.802,86 2.096.057,14",
)

ODOO_FE35234_ROWS = ("[031566] GESTACIÓN REEMPLAZO ESPECIAL PDO 3 $ 78.289,00 5% IVA $ 234.867,00 UNITARIO",)

ODOO_FE64158_ROWS = (
    "[033678] CERDAS REEMPLAZO NUTRIFAT 12 $ 83.507,00 5% IVA $ 1.002.084,00",
    "[033347] CERDAS DESARROLLO MP PDO 40K 4 $ 79.546,00 5% IVA $ 318.184,00",
    "[033315] CERDAS GESTACIÓN TEMPRANA MP PDO 18 $ 127.286,00 5% IVA $ 2.291.148,00",
    "[032207] LECHON 50 SUPREMA PDO 40K 15 $ 82.500,00 5% IVA $ 1.237.500,00",
    "[031567] GESTACIÓN ADULTAS ESPECIAL PDO 35 $ 75.134,00 5% IVA $ 2.629.690,00",
    "[031559] PREINICIADOR FASE 2 ESPECIAL PDO 15 $ 107.689,00 5% IVA $ 1.615.335,00",
    "[031558] PREINICIADOR FASE 1 ESPECIAL PDO 29 $ 174.321,00 5% IVA $ 5.055.309,00",
    "[031557] PREINICIADOR FASE 0 ESPECIAL PDO 7 $ 200.893,00 5% IVA $ 1.406.251,00",
    "[031228] CERDAS LACTANCIA PRIMERIZAS PLUS PDO 25 $ 99.464,00 5% IVA $ 2.486.600,00",
    "[030745] GESTACION PRELACTANCIA PDO ESP 15 $ 82.704,00 5% IVA $ 1.240.560,00 UNITARIO",
)

ODOO_FOOTER_AND_HEADER_NOISE = (
    "DESCRIPCIÓN CANT. IMPUESTOS TOTAL",
    "Unidad(es)",
    "IVA 5% $ 11.184,14",
    "Importe base $ 223.682,86",
    "TOTAL PESO 120,0 KILOGRAMOS",
    "METODO DE PAGO: Consignación bancaria FORMA DE PAGO: Crédito",
    "Fecha de Recibido:",
)

JASPER_HEADING_AND_NUMBER = (
    "Representación Gráfica De Factura Electrónica De Venta",
    "SEÑORES: 901907649-1 DESPACHADO A: 901907649 ORDEN DE COMPRA FACTURA ELECTRÓNICA DE VENTA",
    "AGROINVERSIONES RB S.A.S Cotización 615361 E678191",
)
JASPER_DIAN_RANGE = (
    "RESOLUCION DIAN No.18764070865258 FECHA VIGENCIA DESDE 2024-05-17 HASTA 2026-05-17 "
    "NUMERACION DEL No. E300001 AL E1000000 Página 1 de 1",
)


def _rows(raw: tuple[str, ...]) -> tuple[tuple[int, int, str], ...]:
    return tuple((1, index, text) for index, text in enumerate(raw))


def _by_description(lines: tuple) -> dict[str, object]:
    return {line.description: line for line in lines}


def test_jasper_e678191_rows_parse_with_ex_iva_units() -> None:
    lines = parse_merchandise(_rows(JASPER_E678191_ROWS))

    assert [line.quantity for line in lines] == [
        Decimal("7.0"),
        Decimal("50.0"),
        Decimal("8.0"),
        Decimal("50.0"),
        Decimal("20.0"),
    ]
    assert [line.unit_cost for line in lines] == [
        Decimal("190355.24"),
        Decimal("102558.10"),
        Decimal("74182.86"),
        Decimal("71553.33"),
        Decimal("87644.76"),
    ]
    assert sum(line.quantity for line in lines) == Decimal("135")
    assert "PREINICIADOR FASE 0 ESPECIAL PDO" in [line.description for line in lines]
    assert lines[-1].description == "CERDAS LACTANCIA PRIMERIZAS ESPECIAL"


def test_jasper_e713953_keeps_number_inside_product_name() -> None:
    lines = parse_merchandise(_rows(JASPER_E713953_ROWS))

    assert [line.quantity for line in lines] == [Decimal("55.0"), Decimal("60.0"), Decimal("20.0")]
    lechon = lines[-1]
    assert lechon.description == "LECHON PDO MDO 140"
    assert lechon.unit_cost == Decimal("104802.86")


def test_odoo_inclusive_unit_is_converted_to_ex_iva() -> None:
    lines = parse_merchandise(_rows(ODOO_FE35234_ROWS))

    assert len(lines) == 1
    assert lines[0].quantity == Decimal("3")
    assert lines[0].unit_cost == Decimal("74560.95")
    assert lines[0].description == "GESTACIÓN REEMPLAZO ESPECIAL PDO"


def test_odoo_fe64158_rows_parse_and_drop_glued_header() -> None:
    lines = parse_merchandise(_rows(ODOO_FE64158_ROWS))

    assert len(lines) == 10
    assert sum(line.quantity for line in lines) == Decimal("175")
    by_name = _by_description(lines)
    assert by_name["PREINICIADOR FASE 2 ESPECIAL PDO"].unit_cost == Decimal("102560.95")
    assert by_name["CERDAS REEMPLAZO NUTRIFAT"].unit_cost == Decimal("79530.48")
    assert by_name["GESTACION PRELACTANCIA PDO ESP"].unit_cost == Decimal("78765.71")
    assert all("UNITARIO" not in line.description for line in lines)


def test_odoo_rows_reconcile_to_printed_gross_total() -> None:
    lines = parse_merchandise(_rows(ODOO_FE64158_ROWS))
    gross = sum(line.quantity * line.unit_cost * Decimal("1.05") for line in lines)

    # Printed invoice total for FE64158 is 19,282,661 COP. Rounding per unit stays within one peso.
    assert abs(gross - Decimal("19282661")) < Decimal("1")


def test_footer_and_header_noise_is_not_merchandise() -> None:
    assert parse_merchandise(_rows(ODOO_FOOTER_AND_HEADER_NOISE)) == ()


def test_row_whose_quantity_and_unit_do_not_reconcile_is_skipped() -> None:
    broken = ("[031557] PREINICIADOR FASE 0 ESPECIAL PDO 7 $ 200.893,00 5% IVA $ 9.999.999,00",)
    assert parse_merchandise(_rows(broken)) == ()


def test_jasper_invoice_number_comes_from_heading_and_dian_range() -> None:
    text = "\n".join(
        (*JASPER_HEADING_AND_NUMBER, *JASPER_DIAN_RANGE, *JASPER_E678191_ROWS[:1], "TOTAL BRUTO 12.384.416,20")
    )
    result = assemble((PageText(page_number=1, text=text),))

    assert result.invoice_numbers == ("E678191",)
    assert INVOICE_NUMBER_MISSING not in result.blocking_codes


def test_number_outside_dian_range_is_not_an_invoice() -> None:
    heading_block = (
        "Representación Gráfica De Factura Electrónica De Venta",
        "AGROINVERSIONES RB S.A.S Cotización 615361 E1000001",
        *JASPER_DIAN_RANGE,
    )
    result = assemble((PageText(page_number=1, text="\n".join(heading_block)),))

    assert result.invoice_numbers == ()
    assert INVOICE_NUMBER_MISSING in result.blocking_codes


def test_range_endpoints_without_a_sales_heading_are_not_invoices() -> None:
    result = assemble((PageText(page_number=1, text="\n".join(JASPER_DIAN_RANGE)),))

    assert result.invoice_numbers == ()


def test_jasper_issue_date_comes_from_generation_label_below() -> None:
    lines = ("CL 5 SUR 32 127 OF 109 RUTA FECHA GENERACIÓN", "Tel +57 315 3461697 23/02/2026 10:07:38")

    assert parse_invoice_date(lines) == date(2026, 2, 23)


def test_odoo_issue_date_comes_from_same_line_generation_label_not_due_date() -> None:
    lines = ("CLIENTE: AGROINVERSIONES RB S.A.S FECHA DE GENERACIÓN: 14/07/2026", "F.VENCIMIENTO: 28/08/2026")

    assert parse_invoice_date(lines) == date(2026, 7, 14)


def test_dian_validation_date_is_read_when_generation_label_is_absent() -> None:
    assert parse_invoice_date(("Fecha Validación DIAN: 2026-02-23 10:07:40-05:00",)) == date(2026, 2, 23)


def test_existing_issue_label_keeps_precedence_over_generation_stamp() -> None:
    # Expedición / emisión were the issue labels before this change and must not be overridden.
    assert parse_invoice_date(("Fecha Expedición: 05/03/2026", "FECHA DE GENERACIÓN: 04/03/2026")) == date(2026, 3, 5)
    assert parse_invoice_date(("Fecha de emisión: 05/03/2026", "FECHA DE GENERACIÓN: 04/03/2026")) == date(2026, 3, 5)


def test_ex_iva_unit_reconciles_against_tax_inclusive_total_with_printed_rate() -> None:
    row = "[AB123] PRODUCTO DE PRUEBA 2 $ 100,00 5% IVA $ 210,00"
    lines = parse_merchandise(_rows((row,)))

    assert len(lines) == 1
    assert lines[0].quantity == Decimal("2")
    assert lines[0].unit_cost == Decimal("100.00")


def test_tax_inclusive_unit_with_printed_rate_is_converted_to_ex_iva() -> None:
    row = "[AB123] PRODUCTO DE PRUEBA 2 $ 105,00 5% IVA $ 210,00"
    lines = parse_merchandise(_rows((row,)))

    assert len(lines) == 1
    assert lines[0].unit_cost == Decimal("100.00")


def test_ica_label_never_sets_a_vat_rate() -> None:
    # ICA is a municipal tax. A rate before it must not divide the unit by 1 + rate.
    row = "[AB123] PRODUCTO DE PRUEBA 2 $ 105,00 9,6% ICA $ 210,00"
    lines = parse_merchandise(_rows((row,)))

    assert len(lines) == 1
    assert lines[0].unit_cost == Decimal("105.00")


def test_ambiguous_quantity_unit_pairs_are_skipped() -> None:
    # Two different (quantity, unit) pairs both reconcile with 100, so the row is not trusted.
    assert parse_merchandise(_rows(("[AB123] PRODUCTO DE PRUEBA 2 50 4 25 100",))) == ()


def test_dian_range_printed_on_another_page_still_identifies_the_invoice() -> None:
    footer = "RESOLUCION DIAN NUMERACION DEL No. E300001 AL E1000000"
    heading = "Representación Gráfica De Factura Electrónica De Venta"
    body = f"{heading}\nAGROINVERSIONES Cotización 615361 E678191\nTOTAL 100"
    result = assemble((PageText(page_number=1, text=footer), PageText(page_number=2, text=body)))

    assert result.invoice_numbers == ("E678191",)
    assert INVOICE_NUMBER_MISSING not in result.blocking_codes


def test_accented_numeracion_in_footer_is_recognized() -> None:
    text = (
        "Representación Gráfica De Factura Electrónica De Venta\n"
        "AGROINVERSIONES Cotización 615361 E678191\n"
        "NUMERACIÓN DEL No. E300001 AL E1000000"
    )
    result = assemble((PageText(page_number=1, text=text),))

    assert result.invoice_numbers == ("E678191",)
