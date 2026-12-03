"""Feed stage split (lechón/precebo vs destete) and barn-stage routing for receipt lines."""

from __future__ import annotations

from uuid import uuid4

from piggies_vetpharma_track.domain.receipt_intelligence.barn_routing import (
    BarnStage,
    barns_for_stage,
    normalize_stage_code,
)
from piggies_vetpharma_track.domain.receipt_intelligence.feed_presentation import parse_feed_presentation
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import parse_merchandise


def test_lechon_and_precebo_are_prebaiting_while_preiniciador_is_nursery() -> None:
    assert parse_feed_presentation("LECHON 50 BTO X 40 KG").inferred_stage == "prebaiting"
    assert parse_feed_presentation("PRECEBO 20 KG").inferred_stage == "prebaiting"
    assert parse_feed_presentation("PREINICIADOR FASE 2 ESPECIAL 25 KG").inferred_stage == "nursery"
    assert parse_feed_presentation("INICIADOR 25 KG").inferred_stage == "nursery"
    assert parse_feed_presentation("CONCENTRADO DESTETE 20 KG").inferred_stage == "nursery"


def test_medicine_and_supplies_naming_a_stage_animal_have_no_stage() -> None:
    # Medicine for sows or piglets must not route to a barn stage.
    assert parse_feed_presentation("VACUNA PARA CERDAS 10 ML").inferred_stage is None
    assert parse_feed_presentation("ANTIBIOTICO LECHONES 100 ML").inferred_stage is None
    assert parse_feed_presentation("JERINGA PARA LECHON 5 ML").inferred_stage is None

    rows = [
        (1, 0, "1 VACUNA PARA CERDAS 10 ML 2 50.000,00 100.000,00"),
        (1, 1, "2 ANTIBIOTICO LECHONES 100 ML 1 80.000,00 80.000,00"),
    ]
    assert [line.production_stage for line in parse_merchandise(rows)] == [None, None]


def test_plural_lechones_on_a_feed_line_is_prebaiting() -> None:
    assert parse_feed_presentation("LECHONES 50 BTO X 40 KG").inferred_stage == "prebaiting"


def test_plural_cerdas_rows_are_sow_stage() -> None:
    # Sample receipts print "CERDAS REEMPLAZO" and "CERDAS DESARROLLO" (no gestación/lactancia word).
    assert parse_feed_presentation("CERDAS REEMPLAZO NUTRIFAT 25 KG").inferred_stage == "sow"
    assert parse_feed_presentation("CERDAS DESARROLLO MP PDO 40K").inferred_stage == "sow"


def test_merchandise_line_carries_the_feed_stage_for_routing() -> None:
    lines = [
        (
            1,
            0,
            "031559 2. [031559] PREINICIADOR FASE 2 ESPECIAL 50.0 94 102.558,10 0,0 IVA 5,0 "
            "256.395,24 5.127.904,76 PDO",
        ),
        (1, 1, "2 LECHON 50 BTO X 40 KG 50 BTO 80.000,00 4.000.000,00"),
        (1, 2, "3 CLAVOS 2 10.000,00 20.000,00"),
    ]
    parsed = parse_merchandise(lines)

    assert [line.production_stage for line in parsed[:2]] == ["nursery", "prebaiting"]
    assert all(line.production_stage is None for line in parsed[2:])


def test_stage_code_matching_ignores_case_and_surrounding_space() -> None:
    assert normalize_stage_code("  Prebaiting ") == "prebaiting"
    assert normalize_stage_code("   ") is None
    assert normalize_stage_code(None) is None


def test_barns_for_stage_returns_every_barn_running_that_stage_in_order() -> None:
    first, second, other = uuid4(), uuid4(), uuid4()
    barns = (
        BarnStage(barn_id=first, production_stage_code="prebaiting"),
        BarnStage(barn_id=other, production_stage_code="finisher"),
        BarnStage(barn_id=second, production_stage_code=" PREBAITING "),
    )

    assert barns_for_stage("prebaiting", barns) == (first, second)


def test_no_stage_or_no_matching_barn_routes_nowhere() -> None:
    barn = uuid4()
    unstaged = BarnStage(barn_id=uuid4(), production_stage_code=None)
    barns = (BarnStage(barn_id=barn, production_stage_code="nursery"), unstaged)

    assert barns_for_stage(None, barns) == ()
    assert barns_for_stage("sow", barns) == ()
    assert barns_for_stage("", barns) == ()
    assert barns_for_stage("prebaiting", ()) == ()
