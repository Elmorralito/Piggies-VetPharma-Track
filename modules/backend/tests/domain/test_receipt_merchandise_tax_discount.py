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
