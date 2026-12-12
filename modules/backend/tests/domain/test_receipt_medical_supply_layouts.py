"""Medical and agro-supply invoice layouts: Ivanagro (SAP), Tierragro (The Factory HKA) and Nutrifarm.

Fixtures are the exact physical lines production extraction produced for the sample receipts.
The PDFs are not committed. These suppliers sell medicines and farm supplies, never feed, so their
receipts are read in the general intake and the footer check only asks the user to review.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    INVOICE_NUMBER_MISSING,
    SCOPE_FINAL_PAYABLE,
    SCOPE_MERCHANDISE_SUBTOTAL,
    PageText,
    assemble,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    MerchandiseLine,
    match_supplier_item,
    parse_invoice_date,
    parse_merchandise,
)
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    TOTALS_NOT_PRINTED,
    TOTALS_NOT_RECONCILED,
    PrintedTotals,
    check_receipt_totals,
    read_printed_totals,
)

IVANAGRO_PAGE = (
    "Carrera 43A No. 11B - 145",
    "NIT: 901238059-5",
    "Fecha y Hora de la Creación:",
    "13/02/2026 - 17:47:16",
    "FACTURA ELECTRONICA DE VENTA No: 1855804",
    "CUFE: c6f017c36427ad68dddd5a989305da7f16dfd90fa0ffdab9ea08ecfca18c4ba93f346f0be5e8a0e449935f66c7f13eaf",
    "RAZON SOCIAL: NIT: FECHA FACTURA",
    "AGROINVERSIONES RB S.A.S 901907649-1 2026 02 13",
    "# CODIGO DESCRIPCIÓN CANTIDAD DESC% VALOR UNITARIO IVA TOTAL",
    "09-32-93-0002 475 0 191 53.884 113 CHAPETA PORCINA PP X 2 PIEZAS- UNIDAD",
    "VENC.: 30/12/2030LOTE: 01 CantLote: 475",
    "SON:SESENTA Y CUATRO MIL CIENTO VEINTIDÓS PESOS ******** SUBTOTAL 53,884.00",
    "DESC %0.00 0.00",
    "RETEFUENTE 0.00",
    "AUTORIZACION NUMERACION FACTURACION N°18764104686010 DE ENERO 17 DE 2026 A ENERO 17 DE 2028 AUTORIZADA",
    "DESDE FERI 1850001 HASTA 2000000",
    "IVA 10,237.96",
    "FACTURA POR MANDATO IVANAGRO S.A.",
    "64,122.00",
    "RUTA: TRANSPORTADOR: GUIA: TOTAL",
    "% BASE IVA TOTAL",
    "0 Productos con cadena frio",
    "5 NOMBRE C.C. Y SELLO",
    "19 53.884 10.238 64.122",
    "Fecha - Hora de Impresión: 13/02/2026 - 6:07:13p. m. ORIGINAL Página 1 de 1",
)
IVANAGRO_ROW = IVANAGRO_PAGE[9]

TIERRAGRO_PAGE = (
    "Redondeo Aplicado: 0.00",
    "TOTAL en letras: Ciento Setenta Y Dos Mil Cien Con Cero COP",
    "TOTAL: 172,100.00",
    "TOTAL Recargo Global: 0.00",
    "TOTAL Anticipos: 0.00",
    "TOTAL Descuento Global: 0.00",
    "IVA : 19.00% 420.17 79.83 IVA 79.83",
    "IVA : 0.00% 171,600.00 0.00 TOTAL Base Imponible: 172,020.17",
    "Tipo de Impuestos Monto Base Total SUBTOTAL: 172,020.17",
    "Impuestos Totales",
    "Total Items 4",
    "30+8+8BOLS",
    "4 118614 1.00 94 BOLSA DE PLASTICO REUTILIZADO 420.17 IVA 19.00 79.83 500.00",
    "3 120135 1.00 94 FLUMYZIN X 100 CC 87,200.00 IVA 0.00 0.00 87,200.00",
    "2 100152 1.00 94 ROUND UP ENVASE X 1 LTS 24,000.00 IVA 0.00 0.00 24,000.00",
    "1 100804 1.00 94 GENTAX-100 FCO X 20 ML 60,400.00 IVA 0.00 0.00 60,400.00",
    "# Código Cant. Medida Descripción Valor Unitario % Impuesto Impuesto Descuento Valor Total",
    "Fecha validación: 2026-02-13 13:53:41-05:00",
    "DEL 17 DE JULIO DE 2008 Fecha y Hora de Generación: 2026-02-13 13:53:06",
    "Nro. Doc.: TMCF65310",
    "Factura Electrónica de Venta",
    "N° Resolución: 18764103751643 Prefijo: TMCF Consecutivo: 63640 hasta 500000 Fecha: 2025-12-26 hasta 2026-12-26",
)
TIERRAGRO_ROWS = TIERRAGRO_PAGE[12:16]

NUTRIFARM_PAGE = (
    "mercancías o prestación de servicios descritos en este título - Valor. Número Autorización Electrónica "
    "18764105662634 aprobado en 20260209 prefijo NUT desde el número 5001",
    "Forma de pago: Total a Pagar 18,840.00",
    "Dieciocho mil ochocientos cuarenta pesos m/cte IVA 0% 0.00",
    "Total Bruto 18,840.00",
    "Total items: 1",
    "1 ECOGEL CUCARACHAS x 5GRM 1.00 18,840.00 18,840.00 0.00",
    "Ítem Descripción Cantidad Vr. Total Vr. Unitario Valor Impto.Rete.",
    "Vencimiento 05/06/2026",
    "Expedición 05/06/2026, 10:11",
    "Generación 05/06/2026, 10:11",
    "Tel: (315725281) 0 - Ext. 0 No. NUT 5585",
)
NUTRIFARM_ROW = NUTRIFARM_PAGE[5]


def _rows(lines: tuple[str, ...]) -> list[tuple[int, int, str]]:
    return [(1, index, text) for index, text in enumerate(lines)]


def _footer(page: tuple[str, ...]) -> PrintedTotals:
    """The footer the way the draft reads it: the lines the assembly kept."""
    result = assemble((PageText(page_number=1, text="\n".join(page)),))
    return read_printed_totals(line.raw_text for line in result.line_fragments)


def _checked(page: tuple[str, ...]) -> tuple[tuple[MerchandiseLine, ...], tuple[str, ...], tuple[str, ...]]:
    result = assemble((PageText(page_number=1, text="\n".join(page)),))
    lines = parse_merchandise([(line.page_number, line.line_index, line.raw_text) for line in result.line_fragments])
    check = check_receipt_totals(lines, _footer(page))
    return check.lines, check.mismatches, check.review


# --- Ivanagro (SAP) -------------------------------------------------------------------------------


def test_ivanagro_row_unit_is_the_row_total_over_quantity_and_keeps_the_code() -> None:
    lines = parse_merchandise(_rows((IVANAGRO_ROW,)))

    assert len(lines) == 1
    line = lines[0]
    assert line.description == "CHAPETA PORCINA PP X 2 PIEZAS- UNIDAD"
    assert line.quantity == Decimal("475")
    # The printed unit is rounded to 113; 475 x 113.44 is the printed row total 53,884.
    assert line.unit_cost == Decimal("113.44")
    assert line.quantity * line.unit_cost == Decimal("53884")
    assert line.supplier_sku == "09-32-93-0002"


def test_ivanagro_row_with_unit_pushed_after_long_description() -> None:
    row = "09-26-58-0006 36 0 193 127.800 CATETER POSTCERVICAL ESPUMA GRANDE X UND (KUBUS)- 3.550"
    lines = parse_merchandise(_rows((row,)))

    assert len(lines) == 1
    assert lines[0].quantity == Decimal("36")
    assert lines[0].unit_cost == Decimal("3.55") or lines[0].unit_cost == Decimal("3550")
    assert lines[0].quantity * lines[0].unit_cost == Decimal("127800")
    assert lines[0].iva_percent == Decimal("19")


def test_ivanagro_number_is_the_digits_with_the_prefix_of_the_printed_range() -> None:
    result = assemble((PageText(page_number=1, text="\n".join(IVANAGRO_PAGE)),))

    assert result.invoice_numbers == ("FERI1855804",)
    assert INVOICE_NUMBER_MISSING not in result.blocking_codes


def test_ivanagro_digits_outside_the_printed_range_are_not_an_invoice() -> None:
    page = tuple(line.replace("No: 1855804", "No: 1000000") for line in IVANAGRO_PAGE)
    result = assemble((PageText(page_number=1, text="\n".join(page)),))

    assert result.invoice_numbers == ()
    assert INVOICE_NUMBER_MISSING in result.blocking_codes


def test_ivanagro_issue_date() -> None:
    assert parse_invoice_date(IVANAGRO_PAGE) == date(2026, 2, 13)


def test_ivanagro_footer_comes_from_the_tax_table() -> None:
    printed = _footer(IVANAGRO_PAGE)

    assert printed.merchandise_base == Decimal("53884")
    assert printed.iva == Decimal("10238")
    assert printed.payable == Decimal("64122")


def test_ivanagro_receipt_reconciles_with_nothing_to_review() -> None:
    lines, mismatches, review = _checked(IVANAGRO_PAGE)

    assert len(lines) == 1
    assert mismatches == ()
    assert review == ()


def test_a_tax_table_row_that_the_rate_does_not_explain_is_not_a_footer() -> None:
    printed = read_printed_totals(("19 53.884 99.999 153.883", "% BASE IVA TOTAL"))

    assert printed.merchandise_base is None
    assert printed.payable is None


# --- Tierragro (The Factory HKA) ------------------------------------------------------------------


def test_tierragro_rows_are_read_with_their_codes_and_ex_iva_units() -> None:
    lines = parse_merchandise(_rows(TIERRAGRO_ROWS))

    by_code = {line.supplier_sku: line for line in lines}
    assert set(by_code) == {"118614", "120135", "100152", "100804"}
    assert by_code["100804"].description == "GENTAX-100 FCO X 20 ML"
    assert by_code["100804"].unit_cost == Decimal("60400.00")
    assert by_code["100152"].description == "ROUND UP ENVASE X 1 LTS"
    assert by_code["120135"].unit_cost == Decimal("87200.00")
    # The bag carries 19% IVA. Its printed total is 500.00, and the unit is the ex-IVA 420.17.
    assert by_code["118614"].description == "BOLSA DE PLASTICO REUTILIZADO"
    assert by_code["118614"].unit_cost == Decimal("420.17")
    assert all(line.quantity == Decimal("1.00") for line in lines)


def test_tierragro_row_whose_total_does_not_follow_from_its_columns_is_skipped() -> None:
    broken = ("1 100804 1.00 94 GENTAX-100 FCO X 20 ML 60,400.00 IVA 0.00 0.00 99,999.00",)

    assert parse_merchandise(_rows(broken)) == ()


def test_tierragro_row_with_a_discount_column_gets_the_net_unit() -> None:
    row = ("1 100804 2.00 94 GENTAX-100 FCO X 20 ML 60,400.00 IVA 0.00 0.00 10,000.00 110,800.00",)
    lines = parse_merchandise(_rows(row))

    assert len(lines) == 1
    assert lines[0].quantity == Decimal("2.00")
    assert lines[0].unit_cost == Decimal("55400.000000")


def test_tierragro_number_comes_from_the_document_number_label() -> None:
    result = assemble((PageText(page_number=1, text="\n".join(TIERRAGRO_PAGE)),))

    assert result.invoice_numbers == ("TMCF65310",)
    assert INVOICE_NUMBER_MISSING not in result.blocking_codes


def test_tierragro_date_is_the_generation_stamp_not_the_resolution_validity() -> None:
    assert parse_invoice_date(TIERRAGRO_PAGE) == date(2026, 2, 13)


def test_a_resolution_validity_range_is_not_the_issue_date() -> None:
    assert parse_invoice_date(("Resolución Fecha: 2025-12-26 hasta 2026-12-26",)) is None


def test_tierragro_footer_reads_base_and_tax_from_the_summary_rows() -> None:
    printed = _footer(TIERRAGRO_PAGE)

    assert printed.merchandise_base == Decimal("172020.17")
    assert printed.iva == Decimal("79.83")
    # ``TOTAL: 172,100.00`` starts its line, so assembly stores it as a total and the draft does not read it.
    assert printed.payable is None
    assert printed.units is None


def test_tierragro_receipt_reconciles_with_nothing_to_review() -> None:
    lines, mismatches, review = _checked(TIERRAGRO_PAGE)

    assert len(lines) == 4
    assert mismatches == ()
    assert review == ()


def test_a_total_that_names_its_own_value_does_not_borrow_the_amount_above_it() -> None:
    result = assemble((PageText(page_number=1, text="\n".join(TIERRAGRO_PAGE)),))
    payable = [total.amount_text for total in result.totals if total.scope == SCOPE_FINAL_PAYABLE]

    assert payable.count("172,100.00") == 1
    assert "0.00" not in payable


def test_a_bare_total_label_still_takes_the_amount_printed_above_it() -> None:
    result = assemble((PageText(page_number=1, text="1,121,300.00\nSUBTOTAL"),))

    assert [total.amount_text for total in result.totals] == ["1,121,300.00"]


def test_tierragro_rows_bind_to_the_item_that_has_their_code() -> None:
    from uuid import uuid4

    from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import SupplierItemCandidate

    item = SupplierItemCandidate(item_id=uuid4(), name="Gentamicina 100", base_uom="ml", supplier_sku="100804")
    line = parse_merchandise(_rows(TIERRAGRO_ROWS))[-1]

    assert line.supplier_sku == "100804"
    assert match_supplier_item(line.description, [item], supplier_sku=line.supplier_sku) == item


# --- Nutrifarm ------------------------------------------------------------------------------------


def test_nutrifarm_row_is_read() -> None:
    lines = parse_merchandise(_rows((NUTRIFARM_ROW,)))

    assert len(lines) == 1
    assert lines[0].description == "ECOGEL CUCARACHAS x 5GRM"
    assert lines[0].quantity == Decimal("1.00")
    assert lines[0].unit_cost == Decimal("18840.00")
    assert lines[0].supplier_sku is None


def test_nutrifarm_prints_the_line_total_before_the_unit() -> None:
    row = ("2 ECOGEL CUCARACHAS x 5GRM 3.00 56,520.00 18,840.00 0.00",)
    lines = parse_merchandise(_rows(row))

    assert len(lines) == 1
    assert lines[0].quantity == Decimal("3.00")
    assert lines[0].unit_cost == Decimal("18840.00")


def test_nutrifarm_whole_quantity_row_is_read_from_the_total_then_unit_columns() -> None:
    row = ("2 ECOGEL CUCARACHAS x 5GRM 3 56,520.00 18,840.00 0.00",)
    lines = parse_merchandise(_rows(row))

    assert len(lines) == 1
    assert lines[0].quantity == Decimal("3")
    assert lines[0].unit_cost == Decimal("18840.00")


def test_a_row_with_no_total_then_unit_pair_is_not_guessed() -> None:
    row = ("2 ECOGEL CUCARACHAS x 5GRM 3 99,999.00 18,840.00 0.00",)

    assert parse_merchandise(_rows(row)) == ()


def test_nutrifarm_amount_that_is_not_quantity_times_the_next_is_kept_as_the_unit() -> None:
    row = ("2 ECOGEL CUCARACHAS x 5GRM 3.00 56,520.00 17,000.00 0.00",)
    lines = parse_merchandise(_rows(row))

    assert len(lines) == 1
    assert lines[0].unit_cost == Decimal("56520.00")


def test_nutrifarm_number_and_dates() -> None:
    result = assemble((PageText(page_number=1, text="\n".join(NUTRIFARM_PAGE)),))

    assert result.invoice_numbers == ("NUT5585",)
    assert parse_invoice_date(NUTRIFARM_PAGE) == date(2026, 6, 5)


def test_nutrifarm_receipt_reconciles_with_nothing_to_review() -> None:
    lines, mismatches, review = _checked(NUTRIFARM_PAGE)

    assert len(lines) == 1
    assert mismatches == ()
    assert review == ()


def test_total_bruto_that_starts_its_line_is_a_merchandise_total_with_its_amount() -> None:
    result = assemble((PageText(page_number=1, text="\n".join(NUTRIFARM_PAGE)),))
    by_label = {total.label: total for total in result.totals if total.amount_text}

    assert by_label["total bruto"].amount_text == "18,840.00"
    assert by_label["total bruto"].scope == SCOPE_MERCHANDISE_SUBTOTAL
    # ``Total items: 1`` is a count and does not take the amount printed above it.
    assert all(total.amount_text != "18,840.00" for total in result.totals if total.label == "total")


def test_nutrifarm_footer_is_the_payable_and_the_zero_rate_tax() -> None:
    printed = _footer(NUTRIFARM_PAGE)

    assert printed.payable == Decimal("18840.00")
    assert printed.iva == Decimal("0.00")


# --- Medical receipts are never blocked -----------------------------------------------------------


def test_medical_rows_do_not_read_as_feed() -> None:
    lines = (
        *parse_merchandise(_rows(TIERRAGRO_ROWS)),
        *parse_merchandise(_rows((IVANAGRO_ROW,))),
        *parse_merchandise(_rows((NUTRIFARM_ROW,))),
    )

    assert len(lines) == 6
    assert not any(line.feed_signal for line in lines)


def test_a_footer_that_cannot_be_read_asks_for_review_and_never_a_mismatch() -> None:
    lines = parse_merchandise(_rows(TIERRAGRO_ROWS))
    check = check_receipt_totals(lines, PrintedTotals())

    assert check.mismatches == ()
    assert check.review == (TOTALS_NOT_PRINTED,)
    assert TOTALS_NOT_RECONCILED not in check.review


def test_ivanagro_multi_rate_tax_table_with_trailing_footer_text_sums_all_rates() -> None:
    footer = (
        "SUBTOTAL 1,638,884.00",
        "IVA 26,988.00",
        "% BASE IVA TOTAL",
        "0 1.250.000 0 1.250.000 Productos con cadena frio",
        "5 335.000 16.750 351.750 NOMBRE C.C. Y SELLO",
        "19 53.884 10.238 64.122",
    )
    printed = read_printed_totals(footer)

    assert printed.merchandise_base == Decimal("1638884.00")
    assert printed.iva == Decimal("26988.00")
    assert printed.payable == Decimal("1665872")


def test_ivanagro_retefuente_is_subtracted_when_reconciling_payable() -> None:
    footer = (
        "SUBTOTAL 1,500,000.00",
        "RETEFUENTE 37,500.00",
        "IVA 0.00",
        "TOTAL: 1,462,500.00",
    )
    printed = read_printed_totals(footer)
    lines = (
        MerchandiseLine(
            page_number=1,
            line_index=0,
            raw_text="",
            description="MEDICAMENTO",
            quantity=Decimal("10"),
            unit_cost=Decimal("150000"),
        ),
    )

    check = check_receipt_totals(lines, printed)

    assert printed.subtractive == Decimal("37500.00")
    assert check.mismatches == ()
    assert check.reconciliation is not None
    assert check.reconciliation.money_delta == Decimal("0")


def test_tax_table_row_ignores_non_tax_rates_and_small_trailing_rows() -> None:
    printed = read_printed_totals(
        (
            "3 10 0 10 PRODUCTO GENERICO",
            "5 10 0 10 PRODUCTO PEQUENO",
        )
    )

    assert printed.merchandise_base is None
    assert printed.payable is None
