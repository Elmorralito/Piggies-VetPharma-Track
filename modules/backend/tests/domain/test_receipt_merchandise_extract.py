"""Merchandise + PDF line extraction hardening for Colombian invoice OCR shapes."""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import parse_merchandise
from piggies_vetpharma_track.domain.receipt_intelligence.text_extract import (
    TextToken,
    merge_wrapped_receipt_lines,
    normalize_extracted_line,
    visual_lines,
)


def test_merchandise_shapes_and_header_noise() -> None:
    dense = "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT- UNIDAD"
    dense_parsed = parse_merchandise([(1, 0, dense)])
    assert len(dense_parsed) == 1
    assert dense_parsed[0].quantity == Decimal("1")
    assert dense_parsed[0].unit_cost == Decimal("37500")

    # Boilerplate + SKU; only the product row survives.
    with_noise = parse_merchandise(
        [
            (1, 0, "PBX: 3167700:"),
            (1, 1, "FACTURA ELECTRONICA DE VENTA No: FERI---- 1876663"),
            (1, 2, "AGROINVERSIONES RB S.A.S 901907649-1 2026 06 02"),
            (1, 3, "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT UNIDAD"),
        ]
    )
    assert len(with_noise) == 1 and with_noise[0].line_index == 3

    # OCR-glued column header prefix is stripped; pure header rows are skipped.
    header = "ITEM CÓDIGO DESCRIPCIÓN UM CANT DESC % P CERO IVA % VALOR UN TOTAL"
    glued = f"1 {header} LIPTOSA NIDO TO BTO X 25 KG 1 146.812,00 146.812,00"
    glued_parsed = parse_merchandise([(1, 0, glued)])
    assert len(glued_parsed) == 1
    assert glued_parsed[0].description.upper() == "LIPTOSA NIDO TO BTO X 25 KG"
    assert parse_merchandise([(1, 0, header)]) == ()

    tabular = "1 ALCOHOL BLLA X 3.6 LT UNIDAD 1,00 37.500,00 37.500,00"
    bio_ok = "1 Amoxicillin vial 1,00 12.500,00"
    unitario = "1 PREMEZCLA UNITARIO CERDOS 2,00 10.000,00 20.000,00"
    assert parse_merchandise([(1, 0, tabular)])[0].description.upper().startswith("ALCOHOL")
    assert parse_merchandise([(1, 1, bio_ok)])[0].quantity == Decimal("1.00")
    assert parse_merchandise([(1, 2, unitario)])[0].description.upper().startswith("PREMEZCLA")
    assert parse_merchandise([(1, 3, "random header text only")]) == ()

    # Agralba: $ money + mid-row UoM + percent discount on the last amount.
    agralba = "1 1115040643830 DECOMOTON - N X10ML. CALIER 1 0 UN $ 61,390.00 15.00 $ 61,390.00 $ 52,181.50"
    agralba_parsed = parse_merchandise([(1, 0, agralba)])
    assert len(agralba_parsed) == 1
    assert agralba_parsed[0].quantity == Decimal("1")
    assert agralba_parsed[0].unit_cost == Decimal("61390.00")

    # Amerivet: SOB column UoM + Colombian $49.162 thousands.
    amerivet = "1 0000084 POLIMEVE SOLUBLE SOBRE X 100 GR 4 SOB $49.162 0,00 % 0,00 % $196.648 5 %"
    amerivet_parsed = parse_merchandise([(1, 0, amerivet)])
    assert len(amerivet_parsed) == 1
    assert amerivet_parsed[0].quantity == Decimal("4")
    assert amerivet_parsed[0].unit_cost == Decimal("49162")

    # AgroPic: alphanumeric SKU, no numeric row index.
    agropic = "IAA38 CATETER POST-CERVICAL ESPUMA ADULTA UND 50 0 % $1,646 0 % $82,300"
    agropic_parsed = parse_merchandise([(1, 0, agropic)])
    assert len(agropic_parsed) == 1
    assert agropic_parsed[0].quantity == Decimal("50")
    assert agropic_parsed[0].unit_cost == Decimal("1646")

    # Colanta with IVA column 19 and taxed line total.
    jeringa = "1 13649 JERINGA DES. X2ML 10 01 0 201 19 0 382 2.392"
    jeringa_parsed = parse_merchandise([(1, 0, jeringa)])
    assert len(jeringa_parsed) == 1
    assert jeringa_parsed[0].quantity == Decimal("10")
    assert jeringa_parsed[0].unit_cost == Decimal("201")

    # Bioaditivos split: name/unit/total, quantity on the next OCR row.
    bio_split = parse_merchandise(
        [
            (1, 0, "FORCERIS X 250 ML (166DS) 288,345.00 PRINCI 576,690.00"),
            (1, 1, "2.00 Andres 0 % 3228AA 0 % 0 %"),
        ]
    )
    assert len(bio_split) == 1
    assert bio_split[0].description.upper().startswith("FORCERIS")
    assert bio_split[0].quantity == Decimal("2.00")
    assert bio_split[0].unit_cost == Decimal("288345.00")

    # Dense Ivanagro total-before-unit (promo) columns.
    piggy = "09-13-96-0006 2 0 51 303.300 151.650 PIGGYFAST ORAL BTO X 10 KG (PAPILLA)- UNIDAD"
    piggy_parsed = parse_merchandise([(1, 0, piggy)])
    assert len(piggy_parsed) == 1
    assert piggy_parsed[0].quantity == Decimal("2")
    assert piggy_parsed[0].unit_cost == Decimal("151650")

    # Ivanagro CANT with PI money on the next row (not merged into the code line).
    cant_split = parse_merchandise(
        [
            (1, 0, "Piggyfast Oral Bto X 10 Kg"),
            (1, 1, "10 100000002156 LOTE: 26060068 CANT: 2 VENC: 09/06/2027"),
            (1, 2, "PI 2 0.00% 5.00% 153.338 306.675"),
        ]
    )
    assert len(cant_split) == 1
    assert cant_split[0].quantity == Decimal("2")
    assert cant_split[0].unit_cost == Decimal("153338")


def test_normalize_and_visual_line_wraps() -> None:
    assert normalize_extracted_line("  ALCOHOL\u00a0BLLA  ") == "ALCOHOL BLLA"
    merged = merge_wrapped_receipt_lines(
        (
            "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT-",
            "UNIDAD",
            "PBX: 3167700:",
        )
    )
    assert len(merged) == 2 and "LT UNIDAD" in merged[0]

    tokens = (
        TextToken("11-11-136-0007", 10, 700),
        TextToken("1", 80, 700),
        TextToken("37.500", 120, 700),
        TextToken("37.500", 180, 700),
        TextToken("ALCOHOL BLLA", 240, 700),
        TextToken("ALCOHOL BLLA", 240, 700),
        TextToken("UNIDAD", 240, 688),
    )
    assert any("ALCOHOL" in line and "UNIDAD" in line for line in visual_lines(tokens))
