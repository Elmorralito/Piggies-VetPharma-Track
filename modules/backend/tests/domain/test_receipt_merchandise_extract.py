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
