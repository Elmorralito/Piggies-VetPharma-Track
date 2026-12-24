"""Pure domain tests for Phase 3 ensemble consensus, 4-tier degradation, and fact guardrail."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.insights.ensemble_consensus import (
    ASPECT_ORDER,
    DomainAspectScore,
    DomainDeepLink,
    InferredAlert,
    build_phase3_kev_questions,
    compile_tenant_and_site_passages,
    synthesize_ensemble_analysis,
    verify_analysis_against_facts,
)
from piggies_vetpharma_track.domain.insights.triage_verbalizer import (
    TriageCoverPlaceInput,
    TriageMoneyDeltaInput,
    TriageMoneyInput,
    TriagePpvInput,
    TriageSnapshotInput,
    TriageWasteRateInput,
)


def _snapshot() -> tuple[TriageSnapshotInput, uuid.UUID, uuid.UUID]:
    site_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    barn_id = uuid.UUID("22222222-2222-2222-2222-222222222222")
    item_id = uuid.UUID("33333333-3333-3333-3333-333333333333")
    snap = TriageSnapshotInput(
        start=date(2026, 6, 1),
        end=date(2026, 6, 30),
        previous_start=date(2026, 5, 2),
        previous_end=date(2026, 5, 31),
        cost_visible=True,
        compliance_enabled=True,
        stock_out_places=1,
        at_risk_places=1,
        excess_places=2,
        total_places=5,
        excess_value=(TriageMoneyInput(currency="USD", amount=Decimal("900.00")),),
        received_money=(
            TriageMoneyDeltaInput(
                currency="USD",
                amount=Decimal("5000.00"),
                previous=Decimal("4000.00"),
                change_pct=Decimal("25.00"),
            ),
        ),
        consumed_money=(),
        waste_movements=2,
        waste_money=(
            TriageMoneyDeltaInput(
                currency="USD",
                amount=Decimal("100.00"),
                previous=Decimal("50.00"),
                change_pct=Decimal("100.00"),
            ),
        ),
        waste_rates=(
            TriageWasteRateInput(
                currency="USD",
                rate_pct=Decimal("5.00"),
                target_pct=Decimal("2.00"),
                above_target=True,
            ),
        ),
        expired_lots=1,
        expiring_lots=1,
        expiring_money=(TriageMoneyInput(currency="USD", amount=Decimal("250.00")),),
        ppv_tolerance_pct=Decimal("5.0"),
        ppv_groups=(
            TriagePpvInput(
                group_name="Vendor A",
                currency="USD",
                variance=Decimal("180.00"),
                variance_pct=Decimal("9.0"),
                flagged=True,
            ),
        ),
        best_prices_count=1,
        cover_rows=(
            TriageCoverPlaceInput(
                site_id=site_id,
                site_code="SITE-A",
                site_name="Farm A",
                barn_id=barn_id,
                barn_code="B1",
                item_id=item_id,
                item_code="VAC-1",
                item_name="Vaccine",
                quantity_uom="dose",
                status="stock_out",
                on_hand=Decimal("0"),
                daily_demand=Decimal("10"),
                cover_days=Decimal("0"),
                min_days=Decimal("5"),
                max_days=Decimal("25"),
            ),
        ),
        comparisons=(),
    )
    return snap, site_id, item_id


def _aspects(p_neg: Decimal) -> dict[str, DomainAspectScore]:
    p_pos = Decimal("0.1000")
    p_none = (Decimal("1") - p_neg - p_pos).quantize(Decimal("0.0001"))
    return {
        name: DomainAspectScore(
            aspect=name,
            label="negative" if p_neg >= Decimal("0.50") else "no signal",
            prob_positive=p_pos,
            prob_negative=p_neg,
            prob_no_signal=p_none,
            confidence=max(p_pos, p_neg, p_none),
        )
        for name in ASPECT_ORDER
    }


def test_compile_passages_respects_bounds_and_builds_site_gates() -> None:
    snap, site_id, item_id = _snapshot()
    compiled = compile_tenant_and_site_passages(snap, tenant_name="AgroRB")
    assert len(compiled.tenant_passage) <= 2600
    assert len(compiled.combined_kev_state) <= 20000
    assert site_id in compiled.authorized_site_ids
    assert item_id in compiled.authorized_item_ids
    questions = build_phase3_kev_questions([sp.alias for sp in compiled.site_passages], compliance_enabled=True)
    assert "distress_site_S1" in questions


def test_ensemble_consensus_modes_and_4_tier_degradation() -> None:
    snap, site_id, _ = _snapshot()
    compiled = compile_tenant_and_site_passages(snap)

    # 1. Both models available -> confirmed_critical, not degraded
    full = synthesize_ensemble_analysis(
        snap,
        compiled,
        tenant_finqwen=_aspects(Decimal("0.7500")),
        site_finqwen={site_id: _aspects(Decimal("0.7000"))},
        kev_bottleneck="stock_out",
        kev_disposition="approve_replenishment_or_expedite_po",
        kev_escalate_noul=Decimal("0.8000"),
    )
    assert full.source == "finsentqwen-14b+kev-0.8b"
    assert full.degraded is False
    assert full.consensus_status == "confirmed_critical"

    # 2. Divergent watch when FinSentQwen and Kev disagree by > 0.40
    div = synthesize_ensemble_analysis(
        snap,
        compiled,
        tenant_finqwen=_aspects(Decimal("0.8500")),
        site_finqwen={},
        kev_bottleneck="none",
        kev_disposition="no_intervention_needed",
        kev_escalate_noul=Decimal("0.1000"),
    )
    assert div.consensus_status == "divergent_watch"

    # 3. Kev only (FinSentQwen-14B retired in #316 — healthy primary mode)
    kev_only = synthesize_ensemble_analysis(
        snap,
        compiled,
        tenant_finqwen=None,
        site_finqwen={},
        kev_bottleneck="ppv",
        kev_disposition="renegotiate_or_switch_supplier",
        kev_escalate_noul=Decimal("0.6000"),
    )
    assert kev_only.source == "kev-0.8b+deterministic"
    assert kev_only.degraded is False
    assert kev_only.degraded_reason is None

    # 4. FinSentQwen only (Kev offline)
    fin_only = synthesize_ensemble_analysis(
        snap,
        compiled,
        tenant_finqwen=_aspects(Decimal("0.2000")),
        site_finqwen={},
        kev_bottleneck=None,
        kev_disposition=None,
        kev_escalate_noul=None,
    )
    assert fin_only.source == "finsentqwen-14b+deterministic"
    assert fin_only.degraded is True
    assert fin_only.degraded_reason == "kev_unavailable"

    # 5. Kev offline -> deterministic fallback
    both_off = synthesize_ensemble_analysis(
        snap,
        compiled,
        tenant_finqwen=None,
        site_finqwen={},
        kev_bottleneck=None,
        kev_disposition=None,
        kev_escalate_noul=None,
    )
    assert both_off.source == "deterministic_fallback"
    assert both_off.degraded is True
    assert both_off.degraded_reason == "kev_unavailable"


def test_verify_analysis_against_facts_rejects_out_of_scope_entities() -> None:
    snap, _, _ = _snapshot()
    compiled = compile_tenant_and_site_passages(snap)
    analysis = synthesize_ensemble_analysis(
        snap,
        compiled,
        tenant_finqwen=None,
        site_finqwen={},
        kev_bottleneck=None,
        kev_disposition=None,
        kev_escalate_noul=None,
    )
    verify_analysis_against_facts(
        analysis,
        authorized_site_ids=compiled.authorized_site_ids,
        authorized_item_ids=compiled.authorized_item_ids,
    )

    rogue_alert = InferredAlert(
        alert_id="rogue",
        severity="critical",
        category="stockout_imminent",
        guidance_key="stock_out",
        aspect="operations, supply, and capacity",
        aspect_prob_negative=Decimal("0.8"),
        confidence=Decimal("0.8"),
        site_id=uuid.uuid4(),
        site_code="ROGUE",
        item_id=None,
        item_code=None,
        title="Rogue",
        explanation="Rogue",
        recommended_action="None",
        exposure_money=None,
        deep_links=(DomainDeepLink(href="/insights/stock", label_key="primary"),),
    )
    tampered = type(analysis)(
        source=analysis.source,
        degraded=analysis.degraded,
        degraded_reason=analysis.degraded_reason,
        consensus_status=analysis.consensus_status,
        ensemble_risk_score=analysis.ensemble_risk_score,
        primary_bottleneck=analysis.primary_bottleneck,
        recommended_disposition=analysis.recommended_disposition,
        escalate_noul=analysis.escalate_noul,
        envelope_sha256=analysis.envelope_sha256,
        tenant_analysis=analysis.tenant_analysis,
        site_analyses=analysis.site_analyses,
        insights=analysis.insights,
        alerts=(rogue_alert,),
    )
    with pytest.raises(ValueError, match="out-of-scope site_id"):
        verify_analysis_against_facts(
            tampered,
            authorized_site_ids=compiled.authorized_site_ids,
            authorized_item_ids=compiled.authorized_item_ids,
        )


def test_mismatched_finsent_aspect_keys_degrade_instead_of_raising() -> None:
    snap, site_id, _ = _snapshot()
    compiled = compile_tenant_and_site_passages(snap)
    bogus = {
        f"aspect-{index}": DomainAspectScore(
            aspect="overall company sentiment",
            label="negative",
            prob_positive=Decimal("0.1000"),
            prob_negative=Decimal("0.7000"),
            prob_no_signal=Decimal("0.2000"),
            confidence=Decimal("0.7000"),
        )
        for index in range(len(ASPECT_ORDER))
    }
    analysis = synthesize_ensemble_analysis(
        snap,
        compiled,
        tenant_finqwen=bogus,
        site_finqwen={site_id: bogus},
        kev_bottleneck=None,
        kev_disposition=None,
        kev_escalate_noul=None,
    )
    assert analysis.degraded is True
    verify_analysis_against_facts(
        analysis,
        authorized_site_ids=compiled.authorized_site_ids,
        authorized_item_ids=compiled.authorized_item_ids,
    )
