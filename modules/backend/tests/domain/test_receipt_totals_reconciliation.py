"""Receipt totals reconciliation: printed footer amounts against merchandise lines.

Footers and rows are the exact physical lines production extraction produced for the sample receipts.
The PDFs are not committed.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import MerchandiseLine, parse_merchandise
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    DEFAULT_TOTAL_FORMULA,
    IVA_ESTIMATED,
    IVA_NOT_CONFIRMED,
    PRICE_FROM_TOTALS,
    PRICE_NOTE_FROM_TOTALS,
    PRICE_NOTE_IVA_REMOVED,
    PRICE_NOTE_ZERO,
    PRICE_ZERO_ASSUMED,
    SACKS_SUGGESTED,
    TOTALS_NOT_PRINTED,
    TOTALS_NOT_RECONCILED,
    UNITS_NOT_RECONCILED,
    UNPRICED_LINES,
    WEIGHT_NOT_RECONCILED,
    WEIGHT_NOT_VERIFIED,
    WEIGHT_PER_UNIT_NOT_SACK,
    PrintedTotals,
    ReceiptTotalFormula,
    check_receipt_totals,
    line_weight_kg,
    mark_as_sacks,
    read_printed_totals,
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


def reconcile_receipt_totals(lines: Sequence[MerchandiseLine], printed: PrintedTotals) -> tuple[str, ...]:
    """The codes of every check that contradicts the footer."""
    return check_receipt_totals(lines, printed).mismatches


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


def test_an_unpriced_row_that_the_footer_does_not_explain_stays_a_mismatch() -> None:
    lines = [_line("2", "100.00"), _line("1", None), _line("1", None)]
    printed = PrintedTotals(merchandise_base=Decimal("350.00"))

    # Two rows are unpriced, so the footer cannot say which one costs what.
    assert reconcile_receipt_totals(lines, printed) == (TOTALS_NOT_RECONCILED,)


def test_the_price_given_at_the_end_is_taken_from_the_footer_for_the_one_unpriced_row() -> None:
    lines = [_line("2", "100.00"), _line("2", None)]
    printed = PrintedTotals(merchandise_base=Decimal("500.00"))

    check = check_receipt_totals(lines, printed)

    assert check.mismatches == ()
    assert check.lines[1].unit_cost == Decimal("150.000000")
    assert check.price_notes == {1: PRICE_NOTE_FROM_TOTALS}
    assert check.review == (PRICE_FROM_TOTALS,)


def test_unpriced_rows_are_booked_at_zero_when_the_footer_is_explained_without_them() -> None:
    lines = [_line("2", "100.00"), _line("1", None)]
    printed = PrintedTotals(merchandise_base=Decimal("200.00"))

    check = check_receipt_totals(lines, printed)

    assert check.mismatches == ()
    assert check.lines[1].unit_cost == Decimal("0")
    assert check.price_notes == {1: PRICE_NOTE_ZERO}
    assert check.review == (PRICE_ZERO_ASSUMED,)


def test_the_price_comes_from_payable_less_tax_when_no_base_is_printed() -> None:
    lines = [_line("1", "100.00"), _line("4", None)]
    printed = PrintedTotals(payable=Decimal("1260.00"), iva=Decimal("60.00"))

    check = check_receipt_totals(lines, printed)

    assert check.mismatches == ()
    assert check.lines[1].unit_cost == Decimal("275.000000")


def test_unpriced_rows_with_no_footer_to_settle_them_ask_for_review() -> None:
    check = check_receipt_totals([_line("1", None)], PrintedTotals())

    assert check.mismatches == ()
    assert check.lines[0].unit_cost is None
    assert check.review == (TOTALS_NOT_PRINTED, UNPRICED_LINES)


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


def test_no_printed_totals_blocks_nothing_and_asks_for_review() -> None:
    printed = read_printed_totals(())

    assert printed == PrintedTotals()
    assert reconcile_receipt_totals([_line("1", None)], printed) == ()
    check = check_receipt_totals([_line("1", "100.00")], printed)
    assert check.mismatches == ()
    assert check.review == (TOTALS_NOT_PRINTED,)


def test_no_parsed_rows_against_a_printed_base_is_a_mismatch() -> None:
    check = check_receipt_totals([], PrintedTotals(merchandise_base=Decimal("100.00")))

    assert check.mismatches == (TOTALS_NOT_RECONCILED,)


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


def test_prices_that_include_iva_are_brought_to_ex_iva_with_the_tenant_rate_when_no_iva_is_printed() -> None:
    lines = [_line("2", "525.00")]
    printed = PrintedTotals(merchandise_base=Decimal("1000.00"))

    check = check_receipt_totals(lines, printed, iva_rate=Decimal("5"))

    assert check.mismatches == ()
    assert check.lines[0].unit_cost == Decimal("500.00")
    assert check.price_notes == {0: PRICE_NOTE_IVA_REMOVED}
    assert check.review == (IVA_ESTIMATED,)
    assert check.estimated_iva == Decimal("50.00")


def test_without_a_tenant_rate_an_unexplained_base_stays_a_mismatch() -> None:
    printed = PrintedTotals(merchandise_base=Decimal("1000.00"))

    assert check_receipt_totals([_line("2", "525.00")], printed).mismatches == (TOTALS_NOT_RECONCILED,)
    assert check_receipt_totals([_line("2", "525.00")], printed, iva_rate=Decimal("19")).mismatches == (
        TOTALS_NOT_RECONCILED,
    )


def test_a_printed_iva_is_never_replaced_by_the_tenant_rate() -> None:
    printed = PrintedTotals(merchandise_base=Decimal("1000.00"), iva=Decimal("50.00"), payable=Decimal("1050.00"))

    check = check_receipt_totals([_line("2", "500.00")], printed, iva_rate=Decimal("19"))

    assert check.mismatches == ()
    assert check.review == ()
    assert check.estimated_iva is None


def test_an_unprinted_iva_is_estimated_from_the_tenant_rate_to_explain_the_payable() -> None:
    printed = PrintedTotals(merchandise_base=Decimal("1000.00"), payable=Decimal("1190.00"))

    check = check_receipt_totals([_line("1", "1000.00")], printed, iva_rate=Decimal("19"))

    assert check.mismatches == ()
    assert check.review == (IVA_ESTIMATED,)
    assert check.estimated_iva == Decimal("190.00")


def test_a_payable_that_the_tenant_rate_does_not_explain_is_left_for_review_when_the_base_matches() -> None:
    printed = PrintedTotals(merchandise_base=Decimal("1000.00"), payable=Decimal("1100.00"))

    check = check_receipt_totals([_line("1", "1000.00")], printed, iva_rate=Decimal("19"))

    assert check.mismatches == ()
    assert check.review == (IVA_NOT_CONFIRMED,)


def test_a_payable_alone_that_nothing_explains_is_a_mismatch() -> None:
    printed = PrintedTotals(payable=Decimal("5000.00"))

    assert check_receipt_totals([_line("1", "1000.00")], printed, iva_rate=Decimal("19")).mismatches == (
        TOTALS_NOT_RECONCILED,
    )
    estimated = check_receipt_totals(
        [_line("1", "1000.00")], PrintedTotals(payable=Decimal("1190.00")), iva_rate=Decimal("19")
    )
    assert estimated.mismatches == ()
    assert estimated.review == (IVA_ESTIMATED,)


def _sack_line(sacks: str, weight: str | None, weight_uom: str | None = "kg") -> MerchandiseLine:
    return MerchandiseLine(
        page_number=1,
        line_index=0,
        raw_text="",
        description="CONCENTRADO",
        quantity=Decimal(sacks),
        unit_cost=Decimal("100.00"),
        uom="sack",
        sack_weight=None if weight is None else Decimal(weight),
        sack_weight_uom=weight_uom,
    )


def test_a_row_counted_in_sacks_weighs_sacks_times_the_sack_weight() -> None:
    assert line_weight_kg(_sack_line("135", "40")) == Decimal("5400")
    assert line_weight_kg(_sack_line("10", "50", "lb")) == Decimal("226.796185")
    assert line_weight_kg(_sack_line("3", None)) is None
    assert line_weight_kg(_sack_line("3", None), Decimal("25")) == Decimal("75")


def test_a_row_counted_in_a_mass_unit_weighs_its_quantity() -> None:
    kilos = MerchandiseLine(1, 0, "", "MAIZ", Decimal("250"), Decimal("1"), uom="kg")
    tons = MerchandiseLine(1, 0, "", "MAIZ", Decimal("2"), Decimal("1"), uom="ton")
    each = MerchandiseLine(1, 0, "", "JERINGA", Decimal("2"), Decimal("1"))

    assert line_weight_kg(kilos) == Decimal("250")
    assert line_weight_kg(tons) == Decimal("2000")
    assert line_weight_kg(each) is None


def test_total_peso_is_the_sum_of_the_row_weights_and_matches_the_printed_one() -> None:
    lines = [_sack_line("100", "40"), _sack_line("35", "40")]
    printed = read_printed_totals(("OBSERVACIONES: TOTAL PESO 5.400,00 KG",))

    assert printed.weight_kg == Decimal("5400.00")
    check = check_receipt_totals(lines, printed)
    assert check.total_weight_kg == Decimal("5400")
    assert check.line_weights_kg == (Decimal("4000"), Decimal("1400"))
    assert WEIGHT_NOT_RECONCILED not in check.mismatches


def test_a_printed_total_peso_that_the_sacks_do_not_make_is_a_mismatch() -> None:
    lines = [_sack_line("100", "40")]

    check = check_receipt_totals(lines, PrintedTotals(weight_kg=Decimal("3900")))

    assert check.mismatches == (WEIGHT_NOT_RECONCILED,)


def test_a_printed_total_peso_cannot_be_checked_when_a_sack_weight_is_unknown() -> None:
    lines = [_sack_line("100", "40"), _sack_line("5", None)]

    check = check_receipt_totals(lines, PrintedTotals(weight_kg=Decimal("4200")))

    assert check.total_weight_kg is None
    assert check.mismatches == ()
    assert WEIGHT_NOT_VERIFIED in check.review


def test_the_catalog_sack_weight_fills_in_a_row_that_does_not_print_one() -> None:
    lines = [_sack_line("5", None)]

    check = check_receipt_totals(lines, PrintedTotals(weight_kg=Decimal("125")), catalog_sack_kg={0: Decimal("25")})

    assert check.total_weight_kg == Decimal("125")
    assert check.mismatches == ()


def test_an_odoo_invoice_with_no_iva_anywhere_is_settled_with_the_tenant_rate() -> None:
    # The same invoice as the Odoo sample, with its IVA column and IVA summary removed.
    row = "[031566] GESTACIÓN REEMPLAZO ESPECIAL PDO 3 $ 78.289,00 $ 234.867,00 UNITARIO"
    footer = (
        "OBSERVACIONES: Importe base $ 223.682,86",
        "EMAIL: agroinversionesrbsas@gmail.com SALDO: $ 120.570.059,00",
    )
    lines = parse_merchandise(_rows((row,)), tax_rates=(Decimal("5"),))
    printed = read_printed_totals(footer)

    assert printed.iva is None
    check = check_receipt_totals(lines, printed, iva_rate=Decimal("5"))

    assert check.mismatches == ()
    assert check.review == (IVA_ESTIMATED,)
    assert check.lines[0].unit_cost == Decimal("74560.95")
    assert check.estimated_iva == Decimal("11184.14")


def _unit_row(units: str) -> MerchandiseLine:
    """A row that shows no unit of measure, like the Jasper rows (``TOTAL UNIDADES``)."""
    return MerchandiseLine(1, 0, "", "CONCENTRADO", Decimal(units), Decimal("100.00"))


def test_units_that_weigh_about_forty_kilos_each_are_suggested_as_sacks_not_assumed() -> None:
    lines = [_unit_row("100"), _unit_row("35")]

    check = check_receipt_totals(lines, PrintedTotals(), total_weight_kg=Decimal("5400"))

    assert check.sack_suggestion is not None
    assert check.sack_suggestion.sack_weight_kg == Decimal("40")
    assert check.sack_suggestion.units == Decimal("135")
    assert check.sack_suggestion.weight_kg == Decimal("5400")
    assert SACKS_SUGGESTED in check.review
    # Nothing is counted in sacks until the user confirms.
    assert [line.uom for line in check.lines] == [None, None]
    assert check.total_weight_kg is None


def test_units_that_weigh_about_fifty_kilos_each_are_suggested_as_fifty_kilo_sacks() -> None:
    check = check_receipt_totals([_unit_row("100")], PrintedTotals(), total_weight_kg=Decimal("5000"))

    assert check.sack_suggestion is not None
    assert check.sack_suggestion.sack_weight_kg == Decimal("50")


def test_about_means_within_ten_percent_of_a_sack_size() -> None:
    def suggested(weight: str) -> Decimal | None:
        check = check_receipt_totals([_unit_row("10")], PrintedTotals(), total_weight_kg=Decimal(weight))
        return None if check.sack_suggestion is None else check.sack_suggestion.sack_weight_kg

    assert suggested("360") == Decimal("40")
    assert suggested("440") == Decimal("40")
    assert suggested("441") is None
    assert suggested("449") is None
    assert suggested("450") == Decimal("50")
    assert suggested("550") == Decimal("50")
    assert suggested("551") is None
    assert suggested("359") is None


def test_a_weight_per_unit_that_is_not_a_sack_size_is_reported_and_not_suggested() -> None:
    check = check_receipt_totals([_unit_row("10")], PrintedTotals(), total_weight_kg=Decimal("250"))

    assert check.sack_suggestion is None
    assert WEIGHT_PER_UNIT_NOT_SACK in check.review


def test_no_entered_weight_means_no_suggestion_and_no_note() -> None:
    check = check_receipt_totals([_unit_row("10")], PrintedTotals())

    assert check.sack_suggestion is None
    assert SACKS_SUGGESTED not in check.review
    assert WEIGHT_PER_UNIT_NOT_SACK not in check.review


def test_a_confirmed_sack_size_counts_the_unit_rows_in_sacks_of_that_weight() -> None:
    lines = [_unit_row("100"), _unit_row("35")]

    check = check_receipt_totals(
        lines, PrintedTotals(), total_weight_kg=Decimal("5400"), confirmed_sack_kg=Decimal("40")
    )

    assert [line.uom for line in check.lines] == ["sack", "sack"]
    assert check.total_weight_kg == Decimal("5400")
    assert check.sack_suggestion is None
    assert SACKS_SUGGESTED not in check.review


def test_confirming_a_size_does_not_change_rows_that_already_show_a_unit() -> None:
    kilos = MerchandiseLine(1, 0, "", "MAIZ", Decimal("250"), Decimal("1"), uom="kg")

    marked = mark_as_sacks([kilos, _unit_row("2")], Decimal("50"))

    assert (marked[0].uom, marked[0].sack_weight) == ("kg", None)
    assert (marked[1].uom, marked[1].sack_weight) == ("sack", Decimal("50"))


def test_rows_with_a_known_weight_are_taken_out_before_reading_the_weight_per_unit() -> None:
    known = _sack_line("10", "40")
    lines = [known, _unit_row("10")]

    check = check_receipt_totals(lines, PrintedTotals(), total_weight_kg=Decimal("800"))

    assert check.sack_suggestion is not None
    assert check.sack_suggestion.sack_weight_kg == Decimal("40")
    assert check.sack_suggestion.weight_kg == Decimal("400")


def test_nothing_is_suggested_when_a_row_with_a_unit_has_no_known_weight() -> None:
    check = check_receipt_totals(
        [_sack_line("5", None), _unit_row("10")], PrintedTotals(), total_weight_kg=Decimal("400")
    )

    assert check.sack_suggestion is None
    assert SACKS_SUGGESTED not in check.review


# --- Per-supplier total formula -------------------------------------------------------------------

_EL_REBANO_FOOTER = (
    "SUBTOTAL 644,000.00",
    "DESC %5.00 32,200.00",
    "RETEFUENTE 15,295.00",
    "IVA 15,912.50",
    "TOTAL 612,418.00",
)


def test_footer_separates_discount_from_retention() -> None:
    printed = read_printed_totals(_EL_REBANO_FOOTER)

    assert printed.discount == Decimal("32200.00")
    assert printed.retention == Decimal("15295.00")
    assert printed.subtractive == Decimal("47495.00")


def test_default_formula_is_subtotal_minus_discount_minus_retention_plus_iva() -> None:
    assert ReceiptTotalFormula(discount_sign=-1, retention_sign=-1, iva_sign=1) == DEFAULT_TOTAL_FORMULA
    lines = [_line("1", "644000.00")]
    check = check_receipt_totals(lines, read_printed_totals(_EL_REBANO_FOOTER))

    assert check.mismatches == ()
    assert check.reconciliation is not None
    assert check.reconciliation.money_delta == Decimal("0.00")


def test_a_supplier_that_does_not_withhold_can_ignore_retention() -> None:
    footer = ("SUBTOTAL 1,000.00", "RETEFUENTE 25.00", "IVA 190.00", "TOTAL 1,190.00")
    lines = [_line("1", "1000.00")]
    printed = read_printed_totals(footer)

    assert check_receipt_totals(lines, printed).mismatches == (TOTALS_NOT_RECONCILED,)
    ignore_retention = ReceiptTotalFormula(retention_sign=0)
    assert check_receipt_totals(lines, printed, total_formula=ignore_retention).mismatches == ()


def test_a_supplier_that_adds_a_charge_style_retention() -> None:
    footer = ("SUBTOTAL 1,000.00", "RETEFUENTE 25.00", "IVA 190.00", "TOTAL 1,215.00")
    lines = [_line("1", "1000.00")]
    printed = read_printed_totals(footer)

    add_retention = ReceiptTotalFormula(retention_sign=1)
    assert check_receipt_totals(lines, printed, total_formula=add_retention).mismatches == ()


def test_total_formula_rejects_invalid_signs() -> None:
    with pytest.raises(ValueError):
        ReceiptTotalFormula(iva_sign=2)
