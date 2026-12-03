"""Receipt totals reconciliation: printed footer amounts against merchandise lines.

Footers and rows are the exact physical lines production extraction produced for the sample receipts.
The PDFs are not committed.
"""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import MerchandiseLine, parse_merchandise
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    TOTALS_NOT_RECONCILED,
    UNITS_NOT_RECONCILED,
    PrintedTotals,
    read_printed_totals,
    reconcile_receipt_totals,
)

JASPER_E678191_ROWS = (
    "031557 1. [031557] PREINICIADOR FASE 0 ESPECIAL 7.0 94 190.355,24 0,0 IVA 5,0 66.624,33 1.332.486,67 PDO",
    "031559 2. [031559] PREINICIADOR FASE 2 ESPECIAL 50.0 94 102.558,10 0,0 IVA 5,0 256.395,24 5.127.904,76 PDO",
    "031566 3. [031566] GESTACION REEMPLAZO ESPECIAL 8.0 94 74.182,86 0,0 IVA 5,0 29.673,14 593.462,86 PDO",
    "100000041 4. [031567] GESTACION ADULTAS ESPECIAL 50.0 94 71.553,33 0,0 IVA 5,0 178.883,33 3.577.666,67 PDO",
    "031569 5. [031569] CERDAS LACTANCIA PRIMERIZAS 20.0 94 87.644,76 0,0 IVA 5,0 87.644,76 1.752.895,24 ESPECIAL",
)
JASPER_E678191_FOOTER = (
    "FACTURA REGISTRADA EN BOLSA NACIONAL AGROPECUARIA S.A. Exenta de Retefuente. Decreto 574 de Abril 1 de DESCUENTO",
    "OBSERVACIONES: TOTAL UNIDADES: 135 TOTAL BRUTO 12.384.416,20",
    "2002.Bancolombia Ahorros 609-127837-85 Convenio 23333.Davivienda Ahorros 0359-0000-5725.Bogota "
    "IVA 5,00% 619.220,80",
    "VALOR LETRAS: Trece Millones Tres Mil Seiscientos Treinta Y Siete Peso",
    "VR. TOTAL FACTURA COP 13.003.637,00",
)
ODOO_FE35234_ROW = "[031566] GESTACIÓN REEMPLAZO ESPECIAL PDO 3 $ 78.289,00 5% IVA $ 234.867,00 UNITARIO"
ODOO_FE35234_FOOTER = (
    "de Retefuente. Decreto 574 de Abril 1 de 2002. Bancolombia Ahorros 609 IVA 5% $ 11.184,14",
    "OBSERVACIONES: Importe base $ 223.682,86",
    "EMAIL: agroinversionesrbsas@gmail.com SALDO: $ 120.570.059,00",
)


def _rows(raw: tuple[str, ...]) -> tuple[tuple[int, int, str], ...]:
    return tuple((1, index, text) for index, text in enumerate(raw))


def _line(quantity: str, unit: str | None) -> MerchandiseLine:
    return MerchandiseLine(
        page_number=1,
        line_index=0,
        raw_text="",
        description="PRODUCTO",
        quantity=Decimal(quantity),
        unit_cost=None if unit is None else Decimal(unit),
    )


def test_jasper_footer_is_read_as_printed_components() -> None:
    printed = read_printed_totals(JASPER_E678191_FOOTER)

    assert printed.merchandise_base == Decimal("12384416.20")
    assert printed.iva == Decimal("619220.80")
    assert printed.payable == Decimal("13003637.00")
    assert printed.units == 135


def test_jasper_rows_and_footer_reconcile() -> None:
    lines = parse_merchandise(_rows(JASPER_E678191_ROWS))

    assert reconcile_receipt_totals(lines, read_printed_totals(JASPER_E678191_FOOTER)) == ()


def test_odoo_footer_reconciles_on_base_without_a_printed_payable() -> None:
    lines = parse_merchandise(_rows((ODOO_FE35234_ROW,)))
    printed = read_printed_totals(ODOO_FE35234_FOOTER)

    assert printed.merchandise_base == Decimal("223682.86")
    assert printed.iva == Decimal("11184.14")
    # The SALDO line is the supplier account balance. It must not become the invoice payable.
    assert printed.payable is None
    assert reconcile_receipt_totals(lines, printed) == ()


def test_a_dropped_row_blocks_the_totals_and_the_units() -> None:
    # The dropped row removes both its money and its quantity, so both checks fail.
    lines = parse_merchandise(_rows(JASPER_E678191_ROWS[:-1]))

    assert reconcile_receipt_totals(lines, read_printed_totals(JASPER_E678191_FOOTER)) == (
        TOTALS_NOT_RECONCILED,
        UNITS_NOT_RECONCILED,
    )


def test_a_wrong_payable_blocks_the_totals() -> None:
    footer = tuple(line.replace("13.003.637,00", "13.003.638,00") for line in JASPER_E678191_FOOTER)
    lines = parse_merchandise(_rows(JASPER_E678191_ROWS))

    assert reconcile_receipt_totals(lines, read_printed_totals(footer)) == (TOTALS_NOT_RECONCILED,)


def test_quantity_that_differs_from_printed_units_blocks_units_only() -> None:
    footer = tuple(line.replace("TOTAL UNIDADES: 135", "TOTAL UNIDADES: 136") for line in JASPER_E678191_FOOTER)
    lines = parse_merchandise(_rows(JASPER_E678191_ROWS))

    assert reconcile_receipt_totals(lines, read_printed_totals(footer)) == (UNITS_NOT_RECONCILED,)


def test_an_unpriced_row_blocks_when_totals_are_printed() -> None:
    lines = [_line("2", "100.00"), _line("1", None)]
    printed = PrintedTotals(merchandise_base=Decimal("200.00"))

    assert reconcile_receipt_totals(lines, printed) == (TOTALS_NOT_RECONCILED,)


def test_discounts_and_retentions_are_subtracted_and_freight_is_added() -> None:
    lines = [_line("1", "1000.00")]
    explained = PrintedTotals(
        merchandise_base=Decimal("1000.00"),
        iva=Decimal("190.00"),
        payable=Decimal("1175.00"),
        additive=Decimal("50.00"),
        subtractive=Decimal("65.00"),
    )
    unexplained = PrintedTotals(
        merchandise_base=Decimal("1000.00"),
        iva=Decimal("190.00"),
        payable=Decimal("1190.00"),
        additive=Decimal("50.00"),
        subtractive=Decimal("65.00"),
    )

    assert reconcile_receipt_totals(lines, explained) == ()
    assert reconcile_receipt_totals(lines, unexplained) == (TOTALS_NOT_RECONCILED,)


def test_cents_below_one_peso_are_within_the_tolerance_but_whole_pesos_are_not() -> None:
    assert reconcile_receipt_totals([_line("1", "100.40")], PrintedTotals(merchandise_base=Decimal("100.00"))) == ()
    assert reconcile_receipt_totals([_line("1", "100.60")], PrintedTotals(merchandise_base=Decimal("100.00"))) == (
        TOTALS_NOT_RECONCILED,
    )


def test_no_printed_totals_blocks_nothing() -> None:
    printed = read_printed_totals(())

    assert printed == PrintedTotals()
    assert reconcile_receipt_totals([_line("1", None)], printed) == ()


def test_column_headers_and_account_balances_are_not_totals() -> None:
    printed = read_printed_totals(
        (
            "VALORUNITARIO %DESCUENTO IMPUESTOS VALORNETO VALORTOTAL",
            "EMAIL: agroinversionesrbsas@gmail.com SALDO: $ 96.058.569,00",
        )
    )

    assert printed.payable is None
    assert printed.merchandise_base is None
    assert printed.iva is None


def test_a_repeated_iva_footer_counts_once() -> None:
    printed = read_printed_totals(("IVA 5% $ 11.184,14", "IVA 5% $ 11.184,14"))

    assert printed.iva == Decimal("11184.14")


def test_line_level_iva_is_not_read_as_a_footer_tax() -> None:
    printed = read_printed_totals(("[031566] GESTACIÓN REEMPLAZO ESPECIAL PDO 3 $ 78.289,00 5% IVA $ 234.867,00",))

    assert printed.iva is None
