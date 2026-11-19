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


def test_dense_sku_first_colombian_row_parses_quantity_and_unit() -> None:
    line = "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT- UNIDAD"
    parsed = parse_merchandise([(1, 0, line)])
    assert len(parsed) == 1
    assert "ALCOHOL" in parsed[0].description.upper()
    assert parsed[0].quantity == Decimal("1")
    assert parsed[0].unit_cost == Decimal("37500")


def test_headers_are_not_parsed_as_merchandise() -> None:
    rows = [
        (1, 0, "PBX: 3167700:"),
        (1, 1, "FACTURA ELECTRONICA DE VENTA No: FERI---- 1876663"),
        (1, 2, "AGROINVERSIONES RB S.A.S 901907649-1 2026 06 02"),
        (1, 3, "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT UNIDAD"),
    ]
    parsed = parse_merchandise(rows)
    assert len(parsed) == 1
    assert parsed[0].line_index == 3
    assert "ALCOHOL" in parsed[0].description.upper()


def test_existing_tabular_and_bio_shapes_still_parse() -> None:
    tabular = "1 ALCOHOL BLLA X 3.6 LT UNIDAD 1,00 37.500,00 37.500,00"
    bio_ok = "1 Amoxicillin vial 1,00 12.500,00"
    assert parse_merchandise([(1, 0, tabular)])[0].description.upper().startswith("ALCOHOL")
    assert parse_merchandise([(1, 1, bio_ok)])[0].quantity == Decimal("1.00")
    # ``UNITARIO`` must not be skipped via a bare ``NIT`` substring match.
    unitario = "1 PREMEZCLA UNITARIO CERDOS 2,00 10.000,00 20.000,00"
    assert parse_merchandise([(1, 2, unitario)])[0].description.upper().startswith("PREMEZCLA")
    assert parse_merchandise([(1, 3, "random header text only")]) == ()


def test_normalize_and_merge_hyphen_unit_wraps() -> None:
    assert normalize_extracted_line("  ALCOHOL\u00a0BLLA  ") == "ALCOHOL BLLA"
    merged = merge_wrapped_receipt_lines(
        (
            "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT-",
            "UNIDAD",
            "PBX: 3167700:",
        )
    )
    assert len(merged) == 2
    assert "LT UNIDAD" in merged[0]
    assert merged[1].startswith("PBX")


def test_visual_lines_dedupes_and_merges_unit_wrap() -> None:
    tokens = (
        TextToken("11-11-136-0007", 10, 700),
        TextToken("1", 80, 700),
        TextToken("37.500", 120, 700),
        TextToken("37.500", 180, 700),
        TextToken("ALCOHOL BLLA", 240, 700),
        TextToken("ALCOHOL BLLA", 240, 700),  # duplicate draw
        TextToken("UNIDAD", 240, 688),  # unit wrap on next baseline
    )
    lines = visual_lines(tokens)
    assert any("ALCOHOL" in line and "UNIDAD" in line for line in lines)
