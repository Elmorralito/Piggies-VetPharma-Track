"""Phase 2 domain tests: feed presentation parsing, sack/bulk merchandise, and Kev triage vocabulary."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from piggies_vetpharma_track.domain.receipt_intelligence.feed_presentation import (
    parse_feed_presentation,
)
from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    ReceiptCandidateInput,
    ReceiptLineInput,
    build_receipt_line_triage_questions,
    deterministic_receipt_line_fallback,
    rank_top_candidates,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    names_describe_same_product,
    parse_merchandise,
)


def test_parse_feed_presentation_covers_sack_bulk_and_stage() -> None:
    lechon = parse_feed_presentation("LECHON 50 BTO X 40 KG")
    assert lechon.package_kind == "sack"
    assert lechon.uom_code == "sack"
    assert lechon.unit_weight == Decimal("40")
    assert lechon.unit_weight_uom == "kg"
    assert lechon.inferred_stage == "prebaiting"
    assert lechon.feed_signal is True

    nido = parse_feed_presentation("LIPTOSA NIDO TO BTO X 25 KG")
    assert nido.package_kind == "sack"
    assert nido.unit_weight == Decimal("25")
    assert nido.unit_weight_uom == "kg"

    gestacion = parse_feed_presentation("GESTACION MADRES SACO 50 LB")
    assert gestacion.package_kind == "sack"
    assert gestacion.unit_weight == Decimal("50")
    assert gestacion.unit_weight_uom == "lb"
    assert gestacion.inferred_stage == "sow"

    # Pack weight may be printed in ton as well as kg or lb (``BTO X 1 TON``, ``X 0,5 TM``).
    bto_ton = parse_feed_presentation("CONCENTRADO ENGORDE 10 BTO X 1 TON")
    assert bto_ton.package_kind == "sack"
    assert bto_ton.unit_weight == Decimal("1")
    assert bto_ton.unit_weight_uom == "ton"
    pack_tm = parse_feed_presentation("MAIZ X 0,5 TM")
    assert pack_tm.package_kind == "sack"
    assert pack_tm.unit_weight == Decimal("0.5")
    assert pack_tm.unit_weight_uom == "ton"

    maiz_ton = parse_feed_presentation("MAIZ AMARILLO GRANEL 2.5 TON")
    assert maiz_ton.package_kind == "bulk_weight"
    assert maiz_ton.uom_code == "ton"
    assert maiz_ton.feed_signal is True

    premix_vol = parse_feed_presentation("PREMEZCLA ENGORDE TOLVA 3.2 M3")
    assert premix_vol.package_kind == "bulk_volume"
    assert premix_vol.uom_code == "m3"
    assert premix_vol.inferred_stage == "finisher"


def test_parse_merchandise_extracts_feed_sack_and_bulk_lines_with_inline_uoms() -> None:
    lines = [
        (1, 0, "1 LECHON 50 BTO X 40 KG 50 BTO 80.000,00 4.000.000,00"),
        (1, 1, "2 MAIZ AMARILLO GRANEL 2,5 TON 1.200.000,00 3.000.000,00"),
        (1, 2, "3 PREMEZCLA 500 G 2 10.000,00 20.000,00"),
    ]
    parsed = parse_merchandise(lines)
    assert len(parsed) == 3

    assert parsed[0].description == "LECHON 50 BTO X 40 KG"
    assert parsed[0].quantity == Decimal("50")
    assert parsed[0].unit_cost == Decimal("80000.00")
    assert parsed[0].uom == "sack"
    assert parsed[0].sack_weight == Decimal("40")
    assert parsed[0].sack_weight_uom == "kg"
    assert parsed[0].package_kind == "sack"
    assert parsed[0].feed_signal is True

    assert parsed[1].description == "MAIZ AMARILLO GRANEL"
    assert parsed[1].quantity == Decimal("2.5")
    assert parsed[1].unit_cost == Decimal("1200000.00")
    assert parsed[1].uom == "ton"
    assert parsed[1].package_kind == "bulk_weight"
    assert parsed[1].feed_signal is True

    # Inline unit stripper must not eat embedded pack sizing ("500 G") when 3 numeric columns already exist.
    assert parsed[2].description == "PREMEZCLA 500 G"
    assert parsed[2].quantity == Decimal("2")
    assert parsed[2].unit_cost == Decimal("10000.00")


def test_names_describe_same_product_distinguishes_sack_weights() -> None:
    assert names_describe_same_product("LECHON 50 BULTO 40 KG", "LECHON 50 BTO X 40 KG")
    assert not names_describe_same_product("LECHON 50 BTO X 40 KG", "LECHON 50 BTO X 25 KG")


def test_kev_triage_feed_context_boosts_feed_candidates_and_surfaces_hints() -> None:
    receipt_id = uuid4()
    supply_id = uuid4()
    feed_id = uuid4()
    candidates = (
        ReceiptCandidateInput(
            item_id=supply_id,
            name="BTO X 40 KG INDUSTRIAL",
            base_uom="ea",
            item_class="supply",
        ),
        ReceiptCandidateInput(
            item_id=feed_id,
            name="LECHON 50 BTO X 40 KG",
            base_uom="kg",
            item_class="feed_ingredient",
            sack_weight=Decimal("40"),
        ),
    )

    ranked = rank_top_candidates(
        "LECHON 50 BTO X 40 KG",
        candidates,
        intake_context="feed_mill",
    )
    assert ranked[0][0].item_id == feed_id

    lines = (
        ReceiptLineInput(line_index=0, page_number=1, raw_text="1 LECHON 50 BTO X 40 KG 20 80000 1600000"),
        ReceiptLineInput(line_index=1, page_number=1, raw_text="PBX: 3167700 NIT 900123456-1"),
        ReceiptLineInput(line_index=2, page_number=1, raw_text="FLETE GRANEL TOLVA 1 150000"),
    )
    state, questions, _ = build_receipt_line_triage_questions(
        lines=lines,
        candidates=candidates,
        intake_context="feed_mill",
    )
    assert "intake_context=feed_mill" in state
    assert "BTO/BULTO/SACO/TON" in questions["line_0_kind"]["criteria"]["merchandise_item"]

    fallback = deterministic_receipt_line_fallback(
        receipt_import_id=receipt_id,
        lines=lines,
        candidates=candidates,
        intake_context="feed_mill",
    )
    by_idx = {row.line_index: row for row in fallback.lines}
    assert by_idx[0].kind == "merchandise_item"
    assert by_idx[0].suggested_item_id == feed_id
    assert by_idx[0].suggested_item_class == "feed_ingredient"
    assert by_idx[0].suggested_uom == "sack"
    assert by_idx[0].suggested_sack_weight == Decimal("40")
    assert by_idx[1].kind == "noise"
    assert by_idx[2].kind == "non_inventory_charge"


def test_a_bare_k_after_a_number_on_a_feed_row_is_the_sack_weight_in_kilograms() -> None:
    lechon = parse_feed_presentation("LECHON 50 SUPREMA PDO 40K")
    stage_only = parse_feed_presentation("CERDAS DESARROLLO MP PDO 40K")

    assert (lechon.package_kind, lechon.uom_code, lechon.unit_weight, lechon.unit_weight_uom) == (
        "sack",
        "sack",
        Decimal("40"),
        "kg",
    )
    assert (stage_only.package_kind, stage_only.unit_weight, stage_only.inferred_stage) == (
        "sack",
        Decimal("40"),
        "sow",
    )


def test_a_bare_k_is_not_a_weight_on_medicine_or_when_nothing_says_feed() -> None:
    assert parse_feed_presentation("VACUNA PARA CERDAS 10K").unit_weight is None
    assert parse_feed_presentation("JERINGA 10K").unit_weight is None
