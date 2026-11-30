"""Pure domain tests for Phase 1 & Phase 2 AI verbalizers, builders, and fallbacks."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from piggies_vetpharma_track.domain.insights.triage_verbalizer import (
    TriageComparisonInput,
    TriageCoverPlaceInput,
    TriageMoneyDeltaInput,
    TriageMoneyInput,
    TriagePpvInput,
    TriageSnapshotInput,
    TriageWasteRateInput,
    anonymize_scope_refs,
    build_dashboard_triage_questions,
    compile_overview_triage_state,
    deterministic_fallback_triage,
    synthesize_kev_triage,
)
from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    PriorFeedbackHint,
    ReceiptCandidateInput,
    ReceiptLineInput,
    ReceiptLineTriageSuggestion,
    apply_catalog_choice_hints,
    build_receipt_line_triage_questions,
    dedupe_assist_catalog_claims,
    deterministic_receipt_line_fallback,
    enrich_line_suggestion,
    select_receipt_lines_for_triage,
)
from piggies_vetpharma_track.domain.replenishment.kev_prioritizer import (
    DraftTriageContext,
    build_replenishment_triage_questions,
    deterministic_replenishment_fallback,
)


def _sample_snapshot(*, cost_visible: bool = True, compliance_enabled: bool = True) -> TriageSnapshotInput:
    site_a = uuid.UUID("11111111-1111-1111-1111-111111111111")
    barn_a = uuid.UUID("22222222-2222-2222-2222-222222222222")
    item_a = uuid.UUID("33333333-3333-3333-3333-333333333333")
    return TriageSnapshotInput(
        start=date(2026, 6, 1),
        end=date(2026, 6, 30),
        previous_start=date(2026, 5, 2),
        previous_end=date(2026, 5, 31),
        cost_visible=cost_visible,
        compliance_enabled=compliance_enabled,
        stock_out_places=1,
        at_risk_places=2,
        excess_places=1,
        total_places=8,
        excess_value=(TriageMoneyInput(currency="USD", amount=Decimal("1250.00")),) if cost_visible else (),
        received_money=(
            TriageMoneyDeltaInput(
                currency="USD",
                amount=Decimal("4000.00"),
                previous=Decimal("3500.00"),
                change_pct=Decimal("14.29"),
            ),
        )
        if cost_visible
        else (),
        consumed_money=(
            TriageMoneyDeltaInput(
                currency="COP",
                amount=Decimal("900000"),
                previous=Decimal("850000"),
                change_pct=Decimal("5.88"),
            ),
        )
        if cost_visible
        else (),
        waste_movements=3,
        waste_money=(
            TriageMoneyDeltaInput(
                currency="USD",
                amount=Decimal("120.00"),
                previous=Decimal("80.00"),
                change_pct=Decimal("50.00"),
            ),
        )
        if cost_visible
        else (),
        waste_rates=(
            TriageWasteRateInput(
                currency="USD",
                rate_pct=Decimal("4.50"),
                target_pct=Decimal("2.00"),
                above_target=True,
            ),
        ),
        expired_lots=1 if compliance_enabled else 0,
        expiring_lots=2 if compliance_enabled else 0,
        expiring_money=(TriageMoneyInput(currency="USD", amount=Decimal("310.00")),)
        if (cost_visible and compliance_enabled)
        else (),
        ppv_tolerance_pct=Decimal("5.0") if cost_visible else None,
        ppv_groups=(
            TriagePpvInput(
                group_name="Supplier X",
                currency="USD",
                variance=Decimal("210.00"),
                variance_pct=Decimal("7.50"),
                flagged=True,
            ),
        )
        if cost_visible
        else (),
        best_prices_count=2 if cost_visible else 0,
        cover_rows=(
            TriageCoverPlaceInput(
                site_id=site_a,
                site_code="SITE-A",
                site_name="Farm Alpha",
                barn_id=barn_a,
                barn_code="BARN-1",
                item_id=item_a,
                item_code="MED-01",
                item_name="Amoxicillin",
                quantity_uom="dose",
                status="stock_out",
                on_hand=Decimal("0"),
                daily_demand=Decimal("12"),
                cover_days=Decimal("0"),
                min_days=Decimal("7"),
                max_days=Decimal("30"),
            ),
        ),
        comparisons=(
            TriageComparisonInput(
                po_number="PO-101",
                site_id=site_a,
                site_code="SITE-A",
                item_id=item_a,
                item_code="MED-01",
                supplier_code="SUP-1",
                overbuy=True,
                over_cost=cost_visible,
                on_hand_qty=Decimal("100"),
                received_qty=Decimal("120"),
                wasted_qty=Decimal("0"),
            ),
        ),
    )


def test_verbalizer_anonymizes_uuids_and_strips_cost_when_hidden() -> None:
    hidden = _sample_snapshot(cost_visible=False, compliance_enabled=False)
    state, aliases = compile_overview_triage_state(hidden)

    assert len(state) <= 2400
    assert "11111111-1111-1111-1111-111111111111" not in state
    assert "33333333-3333-3333-3333-333333333333" not in state
    assert "S1" in aliases.alias_to_site
    assert "I1" in aliases.alias_to_item
    assert "1250.00" not in state
    assert "4000.00" not in state
    assert "Expiry:" not in state

    questions = build_dashboard_triage_questions(cost_visible=False, compliance_enabled=False)
    assert "financial_performance" not in questions
    bottleneck = questions["primary_bottleneck"]
    assert hasattr(bottleneck, "criteria")
    assert "ppv" not in bottleneck.criteria
    assert "expiring" not in bottleneck.criteria


def test_anonymize_scope_refs_round_trip() -> None:
    s1 = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
    s2 = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
    i1 = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
    table = anonymize_scope_refs([s2, s1], [i1])
    assert table.site_to_alias[s1] == "S1"
    assert table.site_to_alias[s2] == "S2"
    assert table.alias_to_site["S1"] == s1
    assert table.alias_to_item["I1"] == i1


def test_deterministic_fallback_triage_and_kev_synthesis() -> None:
    snap = _sample_snapshot(cost_visible=True, compliance_enabled=True)
    fallback = deterministic_fallback_triage(snap)
    assert fallback.degraded is True
    assert fallback.source == "deterministic_fallback"
    assert fallback.primary_bottleneck == "stock_out"
    assert fallback.overall_health == "critical"
    assert any(link.href == "/insights/stock" for link in fallback.deep_links)

    synth = synthesize_kev_triage(
        snap,
        choice_answers={
            "primary_bottleneck": ("bought_ahead", Decimal("0.81")),
            "recommended_disposition": ("transfer_from_excess_site", Decimal("0.74")),
        },
        score_answers={
            "financial_performance": Decimal("0.42"),
            "operations_supply_capacity": Decimal("0.55"),
            "demand_commercial": Decimal("0.60"),
            "outlook_expectations": Decimal("0.58"),
            "overall_sentiment": Decimal("0.52"),
        },
        noul_answers={"escalate_to_director": Decimal("0.48")},
    )
    assert synth.degraded is False
    assert synth.source == "kev-0.8b"
    assert synth.primary_bottleneck == "bought_ahead"
    assert synth.overall_health == "watch"


def test_phase2_receipt_triage_and_replenishment_prioritizer() -> None:
    import_id = uuid.uuid4()
    item_id = uuid.uuid4()
    lines = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="Amoxicillin 500mg VFD medicated premix"),
        ReceiptLineInput(line_index=1, page_number=1, raw_text="Flete transporte nacional"),
        ReceiptLineInput(line_index=2, page_number=1, raw_text="IVA 19%"),
    ]
    candidates = [ReceiptCandidateInput(item_id=item_id, name="Amoxicillin 500mg Premix", base_uom="kg")]

    state, questions, ordinals = build_receipt_line_triage_questions(lines=lines, candidates=candidates)
    assert "Amoxicillin" in state
    assert "line_0_requires_medical_compliance_review" in questions
    assert ordinals[0]["C1"].item_id == item_id

    hints = (
        PriorFeedbackHint(
            line_index=0,
            raw_text=lines[0].raw_text,
            vote="down",
            reason="should_be_noise",
            kind_shown="merchandise_item",
        ),
    )
    hinted_state, hinted_questions, _ = build_receipt_line_triage_questions(
        lines=lines,
        candidates=candidates,
        feedback_hints=hints,
    )
    assert "Prior reviewer feedback" in hinted_state
    assert "thumbs-down" in hinted_questions["line_0_kind"]["instructions"]

    fallback = deterministic_receipt_line_fallback(
        receipt_import_id=import_id,
        lines=lines,
        candidates=candidates,
    )
    assert fallback.degraded is True
    assert fallback.lines[0].kind == "merchandise_item"
    assert fallback.lines[0].requires_medical_compliance_review is True
    assert fallback.lines[0].suggested_item_id == item_id
    assert fallback.lines[1].kind == "non_inventory_charge"
    assert fallback.lines[2].kind == "tax_or_retention"

    soft = deterministic_receipt_line_fallback(
        receipt_import_id=import_id,
        lines=lines[:1],
        candidates=candidates,
        feedback_hints=hints,
    )
    assert soft.lines[0].kind == "noise"

    # Address / bank OCR noise must never default to merchandise_item.
    noise_lines = [
        ReceiptLineInput(line_index=10, page_number=1, raw_text="Carrera 43A No. 11B - 145"),
        ReceiptLineInput(
            line_index=11,
            page_number=1,
            raw_text="BANCOLOMBIA Aho 00500000650 - CONVENIO 87596 A NOMBRE DE AGRO",
        ),
    ]
    noise_fallback = deterministic_receipt_line_fallback(
        receipt_import_id=import_id,
        lines=noise_lines,
        candidates=candidates,
    )
    assert noise_fallback.lines[0].kind == "noise"
    assert noise_fallback.lines[1].kind == "noise"

    # Prefer parse_merchandise product rows over raw OCR (address/bank) lines.
    mixed = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="Carrera 43A No. 11B - 145"),
        ReceiptLineInput(
            line_index=1,
            page_number=1,
            raw_text="1 PORCILIS GLASSER INY FCO X 50 ML (25 DOSIS) 4,00 73150,00 292600,00",
        ),
        ReceiptLineInput(
            line_index=2,
            page_number=1,
            raw_text="BANCOLOMBIA Aho 00500000650 - CONVENIO 87596 A NOMBRE DE",
        ),
    ]
    scoped = select_receipt_lines_for_triage(mixed)
    assert len(scoped) == 1
    assert "PORCILIS" in scoped[0].raw_text.upper()
    assert scoped[0].parser_miss is False
    assert "Carrera" not in scoped[0].raw_text
    assert "BANCOLOMBIA" not in scoped[0].raw_text

    # Rescue OCR product-like rows the merchandise parser missed; keep address/bank out.
    catalog_candidates = (ReceiptCandidateInput(item_id=item_id, name="BUTAZINOL NF INY FCO X 50 ML", base_uom="ml"),)
    with_miss = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="Carrera 43A No. 11B - 145"),
        ReceiptLineInput(
            line_index=1,
            page_number=1,
            raw_text="1 PORCILIS GLASSER INY FCO X 50 ML (25 DOSIS) 4,00 73150,00 292600,00",
        ),
        ReceiptLineInput(
            line_index=3,
            page_number=1,
            raw_text="BUTAZINOL NF inyeccion frasco 50ml lote 4421",
        ),
        ReceiptLineInput(
            line_index=4,
            page_number=1,
            raw_text="BANCOLOMBIA Aho 00500000650 - CONVENIO 87596 A NOMBRE DE",
        ),
    ]
    rescued = select_receipt_lines_for_triage(with_miss, candidates=catalog_candidates)
    assert len(rescued) >= 2
    assert any(not row.parser_miss and "PORCILIS" in row.raw_text.upper() for row in rescued)
    miss_rows = [row for row in rescued if row.parser_miss]
    assert len(miss_rows) == 1
    assert "BUTAZINOL" in miss_rows[0].raw_text.upper()
    assert all("Carrera" not in row.raw_text and "BANCOLOMBIA" not in row.raw_text for row in rescued)

    # Mid-line supplier SKU + weak "cr N" address abbrev must still rescue as product.
    tricky = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="Contacto: 6015551212"),
        ReceiptLineInput(
            line_index=1,
            page_number=1,
            raw_text="Producto codigo 11-11-136-0007 ALCOHOL BLLA X 3.6 LT",
        ),
        ReceiptLineInput(
            line_index=2,
            page_number=1,
            raw_text="cr 50 tabletas amoxicilina 500 mg",
        ),
        ReceiptLineInput(line_index=3, page_number=1, raw_text="IVA 19% 12300"),
        ReceiptLineInput(line_index=4, page_number=1, raw_text="FLETE NACIONAL 25000"),
    ]
    tricky_scoped = select_receipt_lines_for_triage(tricky)
    assert len(tricky_scoped) == 2
    assert all(row.parser_miss for row in tricky_scoped)
    assert any("ALCOHOL" in row.raw_text.upper() for row in tricky_scoped)
    assert any("AMOXICILINA" in row.raw_text.upper() for row in tricky_scoped)
    assert all("IVA" not in row.raw_text.upper() and "FLETE" not in row.raw_text.upper() for row in tricky_scoped)
    assert all("Contacto" not in row.raw_text for row in tricky_scoped)

    # Low-confidence Kev "noise" on a strong product row is coerced back to merchandise.
    from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (  # noqa: PLC0415
        synthesize_receipt_kev_triage,
    )

    coerced = synthesize_receipt_kev_triage(
        receipt_import_id=import_id,
        lines=[
            ReceiptLineInput(
                line_index=7,
                page_number=1,
                raw_text="11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT UNIDAD",
                parser_miss=True,
            )
        ],
        candidates=(),
        candidate_ordinals_by_line={},
        choice_answers={
            "line_7_kind": ("noise", Decimal("0.6200")),
            "line_7_catalog_match": ("unmatched", Decimal("0.1000")),
        },
        noul_answers={},
    )
    assert coerced.lines[0].kind == "merchandise_item"

    # Enrichment surfaces catalog near-matches and pending-new when unmatched.
    pending_line = ReceiptLineInput(
        line_index=9,
        page_number=1,
        raw_text="NUEVO PRODUCTO XYZ INY 100 ML",
        parser_miss=True,
    )
    pending_fb = deterministic_receipt_line_fallback(
        receipt_import_id=import_id,
        lines=[pending_line],
        candidates=catalog_candidates,
    )
    assert pending_fb.lines[0].pending_new_product is True
    assert pending_fb.lines[0].parser_miss is True
    # Shared packing tokens (INY/ML) can still clear the 0.50 near-match floor.
    assert pending_fb.lines[0].near_matches
    assert all(m.score >= Decimal("0.5000") for m in pending_fb.lines[0].near_matches)

    # Org reference product (no supplier SKU yet) must promote — not pending-new / Create.
    org_product_id = uuid.uuid4()
    org_only = (
        ReceiptCandidateInput(
            item_id=None,
            name="VAC. CIRCUMVENT PCVM X 50 DOSIS",
            base_uom="ea",
            reference_product_id=org_product_id,
            item_class="medical_product",
        ),
    )
    org_fb = deterministic_receipt_line_fallback(
        receipt_import_id=import_id,
        lines=[
            ReceiptLineInput(
                line_index=11,
                page_number=1,
                raw_text="VAC. CIRCUMVENT PCVM X 50 DOSIS",
                parser_miss=False,
            )
        ],
        candidates=org_only,
    )
    assert org_fb.lines[0].pending_new_product is False
    assert org_fb.lines[0].suggested_item_id is None
    assert org_fb.lines[0].suggested_reference_product_id == org_product_id
    assert org_fb.lines[0].suggested_item_name == "VAC. CIRCUMVENT PCVM X 50 DOSIS"

    weak = enrich_line_suggestion(
        ReceiptLineTriageSuggestion(
            line_index=10,
            page_number=1,
            raw_text="DIR OFICINA BOGOTA TELEFONO",
            kind="merchandise_item",
            kind_confidence=Decimal("0.4000"),
            suggested_item_id=None,
            suggested_item_name=None,
            match_confidence=Decimal("0.0000"),
            requires_medical_compliance_review=False,
            medical_compliance_score=Decimal("0.0000"),
            parser_miss=True,
            pending_new_product=True,
        ),
        candidates=(
            ReceiptCandidateInput(
                item_id=item_id,
                name="PIGGYFAST ORAL BTO X 10 KG",
                base_uom="kg",
            ),
            ReceiptCandidateInput(
                item_id=uuid.uuid4(),
                name="VIRKON LSP X 20L",
                base_uom="l",
            ),
            ReceiptCandidateInput(
                item_id=uuid.uuid4(),
                name="FLUMEG INY FCO X 100 ML",
                base_uom="ml",
            ),
        ),
        parser_miss=True,
    )
    assert weak.near_matches == ()

    # Same catalog neighbor on two unmatched lines: first keeps Similar; second → no match.
    piggy_id = uuid.uuid4()
    shared_catalog = (
        ReceiptCandidateInput(item_id=piggy_id, name="PIGGYFAST ORAL BTO X 10 KG", base_uom="kg"),
        ReceiptCandidateInput(item_id=uuid.uuid4(), name="VIRKON LSP X 20L", base_uom="l"),
    )
    twin_lines = [
        ReceiptLineInput(line_index=20, page_number=1, raw_text="PIGGYFAST ORAL BTO X 10 KG", parser_miss=True),
        ReceiptLineInput(line_index=21, page_number=1, raw_text="producto oral bto x 10 kg extra", parser_miss=True),
    ]
    twin_fb = deterministic_receipt_line_fallback(
        receipt_import_id=import_id,
        lines=twin_lines,
        candidates=shared_catalog,
    )
    first_ids = {m.item_id for m in twin_fb.lines[0].near_matches}
    if twin_fb.lines[0].suggested_item_id is not None:
        first_ids.add(twin_fb.lines[0].suggested_item_id)
    second_ids = {m.item_id for m in twin_fb.lines[1].near_matches}
    if twin_fb.lines[1].suggested_item_id is not None:
        second_ids.add(twin_fb.lines[1].suggested_item_id)
    assert first_ids.isdisjoint(second_ids)
    assert piggy_id in first_ids
    assert piggy_id not in second_ids

    # Pre-Kev: strong exclusive top is reserved so a later line's ordinals omit it (unmatched path).
    _, twin_questions, twin_ordinals = build_receipt_line_triage_questions(
        lines=twin_lines,
        candidates=shared_catalog,
    )
    assert "unmatched" in twin_questions["line_21_catalog_match"]["criteria"]
    assert all(c.item_id != piggy_id for c in twin_ordinals[21].values())

    cleared = dedupe_assist_catalog_claims(
        (
            ReceiptLineTriageSuggestion(
                line_index=30,
                page_number=1,
                raw_text="A",
                kind="merchandise_item",
                kind_confidence=Decimal("0.7000"),
                suggested_item_id=piggy_id,
                suggested_item_name="PIGGYFAST ORAL BTO X 10 KG",
                match_confidence=Decimal("0.9000"),
                requires_medical_compliance_review=False,
                medical_compliance_score=Decimal("0.0500"),
                near_matches=(),
            ),
            ReceiptLineTriageSuggestion(
                line_index=31,
                page_number=1,
                raw_text="B",
                kind="merchandise_item",
                kind_confidence=Decimal("0.7000"),
                suggested_item_id=piggy_id,
                suggested_item_name="PIGGYFAST ORAL BTO X 10 KG",
                match_confidence=Decimal("0.8800"),
                requires_medical_compliance_review=False,
                medical_compliance_score=Decimal("0.0500"),
                pending_new_product=False,
                near_matches=(),
            ),
        )
    )
    assert cleared[0].suggested_item_id == piggy_id
    assert cleared[1].suggested_item_id is None
    assert cleared[1].pending_new_product is True
    assert cleared[1].match_confidence == Decimal("0.0000")

    # Human Similar/Link pick re-injects as catalog choice on the next assist pass.
    linked = apply_catalog_choice_hints(
        (
            ReceiptLineTriageSuggestion(
                line_index=5,
                page_number=1,
                raw_text="algo oral bto x 10",
                kind="merchandise_item",
                kind_confidence=Decimal("0.7000"),
                suggested_item_id=None,
                suggested_item_name=None,
                match_confidence=Decimal("0.0000"),
                requires_medical_compliance_review=False,
                medical_compliance_score=Decimal("0.0500"),
                pending_new_product=True,
                near_matches=(),
            ),
        ),
        feedback_hints=(
            PriorFeedbackHint(
                line_index=5,
                raw_text="algo oral bto x 10",
                vote="up",
                reason="catalog_linked",
                kind_shown="merchandise_item",
                chosen_catalog_name="PIGGYFAST ORAL BTO X 10 KG",
            ),
        ),
        candidates=shared_catalog,
    )
    assert linked[0].suggested_item_id == piggy_id
    assert linked[0].pending_new_product is False

    d1 = DraftTriageContext(
        request_id=uuid.uuid4(),
        item_id=item_id,
        bin_id=uuid.uuid4(),
        suggested_qty=Decimal("20"),
        quantity_uom="kg",
        on_hand=Decimal("0"),
        reorder_point=Decimal("15"),
        average_daily_demand=Decimal("5"),
        lead_time_days=Decimal("3"),
        safety_stock=Decimal("5"),
        peer_excess_available=True,
    )
    d2 = DraftTriageContext(
        request_id=uuid.uuid4(),
        item_id=uuid.uuid4(),
        bin_id=uuid.uuid4(),
        suggested_qty=Decimal("10"),
        quantity_uom="kg",
        on_hand=Decimal("40"),
        reorder_point=Decimal("20"),
        average_daily_demand=Decimal("2"),
        lead_time_days=Decimal("3"),
        safety_stock=Decimal("5"),
        peer_excess_available=False,
    )
    r_state, r_questions = build_replenishment_triage_questions([d1, d2])
    assert "peer_excess_available=True" in r_state
    assert "req_0_urgency" in r_questions
    r_fallback = deterministic_replenishment_fallback([d1, d2])
    assert r_fallback.items[0].request_id == d1.request_id
    assert r_fallback.items[0].recommended_disposition == "transfer_from_excess_site"
    assert r_fallback.items[1].recommended_disposition == "hold_verify_spike"

    # Deterministic fallback must cover > 25 lines without dropping tail lines.
    many_lines = [ReceiptLineInput(line_index=i, page_number=1, raw_text=f"Item line {i}") for i in range(30)]
    many_fallback = deterministic_receipt_line_fallback(
        receipt_import_id=import_id,
        lines=many_lines,
        candidates=candidates,
    )
    assert many_fallback.lines_evaluated == 30
    assert len(many_fallback.lines) == 30
