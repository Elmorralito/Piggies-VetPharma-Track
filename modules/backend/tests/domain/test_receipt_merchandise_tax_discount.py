"""Per-row IVA and discount columns on medicament and feed receipts (inline OCR-line fixtures).

A printed row carries its IVA as a percent column and its line discount as a percent column when the
supplier prints one. The parser reads both, nets the discount out of the unit price (ex-IVA), and
keeps the printed line total the row reconciles with: quantity × net unit × (1 + IVA).
"""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    ReceiptLineInput,
    select_receipt_lines_for_triage,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import parse_merchandise
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    check_receipt_totals,
    read_printed_totals,
)


def _one(raw_text: str):
    rows = parse_merchandise(((1, 0, raw_text),))
    assert len(rows) == 1, f"expected one merchandise row for {raw_text!r}, got {rows}"
    return rows[0]


def test_iva_percent_column_is_read_and_row_is_not_dropped() -> None:
    # Before this fix a ``19%`` column stopped the column walk, so the row was never parsed.
    line = _one("1 VIT001 VITAMINA AD3E UND 5 12.000 19% 71.400")

    assert line.quantity == Decimal("5")
    assert line.unit_cost == Decimal("12000")
    assert line.iva_percent == Decimal("19")
    assert line.discount_percent is None
    assert line.line_total == Decimal("71400")


def test_discount_and_iva_columns_net_the_unit_and_reconcile_the_total() -> None:
    line = _one("2 VAC002 VACUNA PORCILIS PRRS UND 2 50.000 10% 19% 107.100")

    assert line.quantity == Decimal("2")
    assert line.discount_percent == Decimal("10")
    assert line.iva_percent == Decimal("19")
    # The unit is net of the discount and ex-IVA: 50.000 × (1 - 10%).
    assert line.unit_cost == Decimal("45000")
    # quantity × unit × (1 + IVA) reproduces the printed total.
    assert line.quantity * line.unit_cost * (Decimal("1") + line.iva_percent / 100) == Decimal("107100")
    assert line.line_total == Decimal("107100")


def test_zero_percent_iva_column_is_kept_as_zero_not_missing() -> None:
    line = _one("5 ALM005 CONCENTRADO CERDO LEVANTE BTO 3 60.000 0% 180.000")

    assert line.quantity == Decimal("3")
    assert line.unit_cost == Decimal("60000")
    assert line.iva_percent == Decimal("0")
    assert line.line_total == Decimal("180000")
    assert line.uom == "sack"


def test_iva_header_word_between_rate_and_amount_is_skipped() -> None:
    line = _one("1 VIT001 VITAMINA AD3E UND 5 12.000 19% IVA 71.400")

    assert line.iva_percent == Decimal("19")
    assert line.unit_cost == Decimal("12000")
    assert line.line_total == Decimal("71400")


def test_feed_row_with_discount_and_iva_columns_keeps_sack_weight_in_the_name() -> None:
    line = _one("8 MAIZ AMARILLO X 40 KG BTO 4 80.000 10% 5% 302.400")

    assert line.description == "MAIZ AMARILLO X 40 KG"
    assert line.uom == "sack"
    assert line.quantity == Decimal("4")
    assert line.discount_percent == Decimal("10")
    assert line.iva_percent == Decimal("5")
    assert line.unit_cost == Decimal("72000")
    assert line.line_total == Decimal("302400")


def test_percent_columns_never_invent_a_row_that_does_not_reconcile() -> None:
    # 3 × 10.000 = 30.000, not 25.000 with or without IVA: the row must stay unpriced out, not guessed.
    assert parse_merchandise(((1, 0, "1 X1 PRODUCTO DE PRUEBA UND 3 10.000 19% 25.000"),)) == ()


def test_factory_hka_row_reads_its_iva_rate_and_supplier_code() -> None:
    line = _one("4 118614 1.00 94 GUANTE NITRILO 420.17 IVA 19.00 79.83 500.00")

    assert line.description == "GUANTE NITRILO"
    assert line.supplier_sku == "118614"
    assert line.iva_percent == Decimal("19.00")
    assert line.line_total == Decimal("500.00")


def test_net_discounted_rows_reconcile_with_the_printed_footer() -> None:
    rows = parse_merchandise(
        ((1, 0, "2 VAC002 VACUNA PORCILIS PRRS UND 2 50.000 10% 19% 107.100"),)
    ) + parse_merchandise(((1, 1, "5 ALM005 CONCENTRADO CERDO LEVANTE BTO 3 60.000 0% 180.000"),))
    printed = read_printed_totals(("SUBTOTAL 270.000", "IVA 19,00% 17.100", "VALOR TOTAL 287.100"))

    check = check_receipt_totals(rows, printed)

    # Base 2 × 45.000 + 3 × 60.000 = 270.000 and tax 17.100 explain the payable total.
    assert check.mismatches == ()
    assert check.review == ()


def test_kev_keeps_a_product_row_whose_iva_is_a_column_and_drops_the_tax_summary() -> None:
    product = "1 VIT001 VITAMINA AD3E UND 5 12.000 19% IVA 71.400"
    summary = "IVA 5% $ 11.184,14"
    lines = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text=product),
        ReceiptLineInput(line_index=1, page_number=1, raw_text=summary),
    ]

    selected = select_receipt_lines_for_triage(lines)

    assert [line.line_index for line in selected] == [0]


def test_ivanagro_glued_iva_and_row_number_columns_decode_rates_and_totals() -> None:
    rows = parse_merchandise(
        (
            (1, 0, "05-11-61-0001 1 0 193 99.600 99.600 DOBESAN CNE X 20 LT- UNIDAD"),
            (1, 1, "11-26-58-0230 2 0 196 45.300 22.650 GUANTE LATEX TALLA L CJA X 100 UND (AGH)- UNIDAD"),
            (1, 2, "09-13-96-0006 2 0 58 335.000 167.500 PIGGYFAST ORAL BTO X 10 KG (PAPILLA)- UNIDAD"),
            (1, 3, "09-3-101-0005 1 0 010 205.150 205.150 ZUPREVO 40 INY FCO X 100 ML- UNIDAD"),
            (1, 4, "09-32-93-0002 475 0 191 53.884 113 CHAPETA PORCINA PP X 2 PIEZAS- UNIDAD"),
        )
    )

    assert len(rows) == 5
    assert [row.iva_percent for row in rows] == [
        Decimal("19"),
        Decimal("19"),
        Decimal("5"),
        Decimal("0"),
        Decimal("19"),
    ]
    assert [row.line_total for row in rows] == [
        Decimal("99600"),
        Decimal("45300"),
        Decimal("335000"),
        Decimal("205150"),
        Decimal("53884"),
    ]
    assert rows[4].unit_cost == Decimal("113.440000")


def test_bioaditivos_row_reads_discount_sku_iva_and_total() -> None:
    rows = parse_merchandise(((1, 0, "1 FORCERIS X 250 ML (166DS) 2.00 268,965.00 0 % 5098AA 0 % 537,930.00 0 %"),))

    assert len(rows) == 1
    row = rows[0]
    assert row.quantity == Decimal("2.00")
    assert row.unit_cost == Decimal("268965.00")
    assert row.discount_percent is None
    assert row.iva_percent == Decimal("0")
    assert row.line_total == Decimal("537930.00")
    assert row.supplier_sku == "5098AA"


def test_ivanagro_row_with_nonzero_line_discount_reconciles_net_unit() -> None:
    rows = parse_merchandise(((1, 0, "05-11-61-0001 2 10 193 90.000 50.000 DOBESAN CNE X 20 LT- UNIDAD"),))

    assert len(rows) == 1
    row = rows[0]
    assert row.quantity == Decimal("2")
    assert row.unit_cost == Decimal("45000.000000")
    assert row.discount_percent == Decimal("10")
    assert row.iva_percent == Decimal("19")
    assert row.line_total == Decimal("90000")


def test_small_number_columns_do_not_false_match_one_peso_tolerance() -> None:
    # 2 * 10 = 20 must not match 19 under the 1-peso rounding floor (reserved for totals >= 100).
    rows = parse_merchandise(((1, 0, "6 VAC006 VACUNA PORCILIS 2 50.000 10 19 107.100"),))

    assert all(row.line_total != Decimal("19") for row in rows)


def test_ivanagro_feri_1849798_reconciles_global_discount_retefuente_and_mixed_iva() -> None:
    rows = parse_merchandise(
        (
            (1, 0, "03-7-61-0006 1 0 01 63.700 63.700 BUTAZINOL NF INY FCO X 50 ML- UNIDAD"),
            (1, 1, "05-32-110-0002 1 0 02 139.450 139.450 CALFOSVIT SELENIO INY FCO X 250 ML- UNIDAD"),
            (1, 2, "05-11-61-0001 1 0 193 99.600 99.600 DOBESAN CNE X 20 LT- UNIDAD"),
            (1, 3, "04-32-126-0022 1 0 04 167.800 167.800 EDO ATP INY FCO X 250 ML- UNIDAD"),
            (1, 4, "05-32-26-0011 1 0 05 23.750 23.750 GLUCONATO CALCIO INY FCO X 250 ML (VECOL)- UNIDAD"),
            (1, 5, "11-26-58-0230 2 0 196 45.300 22.650 GUANTE LATEX TALLA L CJA X 100 UND (AGH)- UNIDAD"),
            (1, 6, "05-7-42-0011 1 0 07 123.650 123.650 INFLACOR INY FCO X 50 ML- UNIDAD"),
            (1, 7, "09-13-96-0006 2 0 58 335.000 167.500 PIGGYFAST ORAL BTO X 10 KG (PAPILLA)- UNIDAD"),
            (1, 8, "05-3-22-0003 2 0 09 59.000 29.500 TRIPEN L.A. INY FCO X 6 MILLONES DE UI- UNIDAD"),
            (1, 9, "09-3-101-0005 1 0 010 205.150 205.150 ZUPREVO 40 INY FCO X 100 ML- UNIDAD"),
        )
    )
    printed = read_printed_totals(
        (
            "SUBTOTAL 1,262,400.00",
            "DESC %5.00 63,120.00",
            "RETEFUENTE 29,982.00",
            "IVA 42,066.95",
            "TOTAL 1,211,365.00",
        )
    )

    check = check_receipt_totals(rows, printed)

    assert len(rows) == 10
    assert printed.subtractive == Decimal("93102.00")
    assert printed.payable == Decimal("1211365.00")
    assert check.mismatches == ()


def test_ivanagro_1855802_reconciles_global_discount_and_mixed_iva() -> None:
    rows = parse_merchandise(
        (
            (1, 0, "09-13-96-0006 2 0 51 335.000 167.500 PIGGYFAST ORAL BTO X 10 KG (PAPILLA)- UNIDAD"),
            (1, 1, "09-26-136-0009 10 0 192 23.500 2.350 CATETER ESPONJA NULIPARA X UND (KUBUS)- UNIDAD"),
        )
    )
    printed = read_printed_totals(
        (
            "SUBTOTAL 358,500.00",
            "DESC %5.00 17,925.00",
            "RETEFUENTE 0.00",
            "IVA 20,154.25",
            "TOTAL 360,729.00",
        )
    )

    check = check_receipt_totals(rows, printed)

    assert len(rows) == 2
    assert [row.iva_percent for row in rows] == [Decimal("5"), Decimal("19")]
    assert check.mismatches == ()


def test_bioaditivos_17774_and_perez_y_cardona_65310_reconcile_cleanly() -> None:
    bio_rows = parse_merchandise(((1, 0, "1 FORCERIS X 250 ML (166DS) 2.00 268,965.00 0 % 5098AA 0 % 537,930.00 0 %"),))
    bio_printed = read_printed_totals(("Total Bruto 537,930.00", "IVA 0% 0.00", "Total a Pagar 537,930.00"))
    assert check_receipt_totals(bio_rows, bio_printed).mismatches == ()

    pyc_rows = parse_merchandise(
        (
            (1, 0, "1 100804 1.00 94 GENTAX-100 FCO X 20 ML 60,400.00 IVA 0.00 0.00 60,400.00"),
            (1, 1, "2 100152 1.00 94 ROUND UP ENVASE X 1 LTS 24,000.00 IVA 0.00 0.00 24,000.00"),
            (1, 2, "3 120135 1.00 94 FLUMYZIN X 100 CC 87,200.00 IVA 0.00 0.00 87,200.00"),
            (1, 3, "4 118614 1.00 94 BOLSA DE PLASTICO REUTILIZADO 420.17 IVA 19.00 79.83 500.00"),
        )
    )
    pyc_printed = read_printed_totals(("SUBTOTAL: 172,020.17", "IVA 79.83", "TOTAL: 172,100.00"))
    assert len(pyc_rows) == 4
    assert [row.iva_percent for row in pyc_rows] == [
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("19.00"),
    ]
    assert check_receipt_totals(pyc_rows, pyc_printed).mismatches == ()


def test_line_corrections_apply_discount_and_iva_percent_and_default_report_to_zero() -> None:
    from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
        LineCorrection,
        _apply_line_corrections,
        _report,
    )

    rows = parse_merchandise(((1, 0, "1 FORCERIS X 250 ML (166DS) 2.00 268,965.00 0 % 5098AA 0 % 537,930.00 0 %"),))
    initial_report = _report(rows, {})
    assert initial_report[0].discount_percent == Decimal("0")
    assert initial_report[0].iva_percent == Decimal("0")

    corrected = _apply_line_corrections(
        rows,
        (
            LineCorrection(
                line_index=0,
                quantity=Decimal("2"),
                unit_cost=Decimal("50000"),
                discount_percent=Decimal("10"),
                iva_percent=Decimal("19"),
            ),
        ),
    )
    assert corrected[0].unit_cost == Decimal("45000.000000")
    assert corrected[0].discount_percent == Decimal("10")
    assert corrected[0].iva_percent == Decimal("19")
    assert corrected[0].line_total == Decimal("107100.00000000")
    corrected_report = _report(corrected, {})
    assert corrected_report[0].discount_percent == Decimal("10")
    assert corrected_report[0].iva_percent == Decimal("19")

    # Editing only discount_percent recovers the pre-discount gross unit (50,000) without double-discounting.
    discount_only = _apply_line_corrections(
        corrected,
        (LineCorrection(line_index=0, discount_percent=Decimal("20")),),
    )
    assert discount_only[0].unit_cost == Decimal("40000.000000")
    assert discount_only[0].discount_percent == Decimal("20")
    assert discount_only[0].iva_percent == Decimal("19")
    assert discount_only[0].line_total == Decimal("95200.00000000")

    # 100% discount boundary produces 0 net cost and 0 line total.
    free_line = _apply_line_corrections(
        corrected,
        (LineCorrection(line_index=0, discount_percent=Decimal("100")),),
    )
    assert free_line[0].unit_cost == Decimal("0.000000")
    assert free_line[0].line_total == Decimal("0.00000000")

    # Colon-separated abbreviated footer discount also reconciles as subtractive.
    colon_totals = read_printed_totals(("SUBTOTAL 100,000.00", "DESC 5%: 5,000.00", "TOTAL 95,000.00"))
    assert colon_totals.subtractive == Decimal("5000.00")


def test_manual_lines_append_to_parsed_rows_reconcile_totals_and_reject_foreign_item() -> None:
    from uuid import uuid4

    import pytest

    from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
        ManualReceiptLine,
        _append_manual_lines,
        _report,
    )
    from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptManualLineItemError
    from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import SupplierItemCandidate

    parsed = parse_merchandise(((1, 0, "1 VIT001 VITAMINA AD3E UND 1 50.000 0% 50.000"),))
    printed = read_printed_totals(("SUBTOTAL 140.000", "IVA 19,00% 17.100", "VALOR TOTAL 157.100"))
    assert check_receipt_totals(parsed, printed).mismatches == ("TOTALS_NOT_RECONCILED",)

    item_id = uuid4()
    cand = SupplierItemCandidate(
        item_id=item_id,
        name="VACUNA PORCILIS PRRS",
        base_uom="ea",
        item_class="medical_product",
    )
    combined, manual_matched = _append_manual_lines(
        parsed,
        (
            ManualReceiptLine(
                item_id=item_id,
                quantity=Decimal("2"),
                unit_cost=Decimal("50000"),
                discount_percent=Decimal("10"),
                iva_percent=Decimal("19"),
            ),
        ),
        (cand,),
    )
    assert len(combined) == 2
    assert combined[1].description == "VACUNA PORCILIS PRRS"
    assert combined[1].unit_cost == Decimal("45000.000000")
    assert combined[1].discount_percent == Decimal("10")
    assert combined[1].iva_percent == Decimal("19")
    assert manual_matched[1] == cand
    assert check_receipt_totals(combined, printed).mismatches == ()

    report = _report(combined, manual_matched)
    assert report[1].included is True
    assert report[1].matched_item_id == item_id

    foreign_id = uuid4()
    with pytest.raises(ReceiptManualLineItemError):
        _append_manual_lines(
            parsed,
            (ManualReceiptLine(item_id=foreign_id, quantity=Decimal("1"), unit_cost=Decimal("1000")),),
            (cand,),
        )
