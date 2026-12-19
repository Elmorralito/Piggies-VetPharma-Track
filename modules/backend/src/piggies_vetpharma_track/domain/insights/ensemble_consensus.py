"""Pure domain Phase 3 ensemble synthesizer, 4-tier fallback matrix, and fact/scope guardrail."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal
from uuid import UUID

from piggies_vetpharma_track.domain.insights.triage_verbalizer import (
    DeepLinkLabelKey,
    DomainChoiceQuestion,
    DomainNoulQuestion,
    DomainQuestionSpec,
    HealthStatus,
    ScopeRefAliasTable,
    TriageCoverPlaceInput,
    TriageMoneyInput,
    TriageSnapshotInput,
    anonymize_scope_refs,
    build_dashboard_triage_questions,
)

AspectName = Literal[
    "financial performance",
    "demand and commercial traction",
    "operations, supply, and capacity",
    "outlook and expectations",
    "overall company sentiment",
]
SentimentLabel = Literal["positive", "negative", "no signal"]
ConsensusStatus = Literal["confirmed_critical", "confirmed_warning", "divergent_watch", "healthy"]
AlertSeverity = Literal["info", "warning", "critical"]

ASPECT_ORDER: tuple[AspectName, ...] = (
    "financial performance",
    "demand and commercial traction",
    "operations, supply, and capacity",
    "outlook and expectations",
    "overall company sentiment",
)

_MAX_FINQWEN_CHARS = 2600
_MAX_KEV_CHARS = 20000
_ZERO = Decimal("0")
_ONE = Decimal("1")


@dataclass(frozen=True, slots=True)
class DomainAspectScore:
    """Pure domain representation of one 3-class financial aspect score."""

    aspect: AspectName
    label: SentimentLabel
    prob_positive: Decimal
    prob_negative: Decimal
    prob_no_signal: Decimal
    confidence: Decimal


@dataclass(frozen=True, slots=True)
class DomainDeepLink:
    """Actionable link aligned with ``insightsTriage.ts``."""

    href: str
    label_key: DeepLinkLabelKey


@dataclass(frozen=True, slots=True)
class CompiledSitePassage:
    """Severity-ranked, bounded passage for one authorized site."""

    site_id: UUID
    site_code: str
    site_name: str
    alias: str
    company_label: str
    passage_text: str
    severity_score: Decimal


@dataclass(frozen=True, slots=True)
class CompiledPassages:  # pylint: disable=too-many-instance-attributes
    """Bounded passages, entity allowlists, and deterministic SHA-256."""

    tenant_company: str
    tenant_passage: str
    site_passages: tuple[CompiledSitePassage, ...]
    kev_site_aliases: tuple[str, ...]
    combined_kev_state: str
    aliases: ScopeRefAliasTable
    authorized_site_ids: frozenset[UUID]
    authorized_item_ids: frozenset[UUID]
    envelope_sha256: str


@dataclass(frozen=True, slots=True)
class LocationAnalysisSlice:
    """Tenant or per-site 5-aspect financial sentiment assessment."""

    site_id: UUID | None
    site_code: str | None
    site_name: str | None
    health_status: HealthStatus
    overall_sentiment: DomainAspectScore
    aspects: tuple[DomainAspectScore, ...]
    executive_summary: str


@dataclass(frozen=True, slots=True)
class FinancialInsightItem:  # pylint: disable=too-many-instance-attributes
    """Grounded financial or operational insight."""

    insight_id: str
    category: Literal[
        "working_capital",
        "procurement_ppv",
        "supplier_consolidation",
        "turnover_efficiency",
        "shrinkage_control",
        "expiry_management",
    ]
    aspect: AspectName
    sentiment: SentimentLabel
    confidence: Decimal
    site_id: UUID | None
    site_code: str | None
    headline: str
    narrative: str
    impact_money: tuple[TriageMoneyInput, ...] | None
    supporting_metrics: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class InferredAlert:  # pylint: disable=too-many-instance-attributes
    """Actionable alert corroborated by domain thresholds and model consensus."""

    alert_id: str
    severity: AlertSeverity
    category: Literal[
        "stockout_imminent",
        "excess_capital_tied",
        "ppv_breach",
        "supplier_saving_opportunity",
        "waste_spike",
        "expiry_writeoff_risk",
        "bought_ahead_stagnation",
        "consumption_band_anomaly",
    ]
    guidance_key: str
    aspect: AspectName
    aspect_prob_negative: Decimal
    confidence: Decimal
    site_id: UUID | None
    site_code: str | None
    item_id: UUID | None
    item_code: str | None
    title: str
    explanation: str
    recommended_action: str
    exposure_money: tuple[TriageMoneyInput, ...] | None
    deep_links: tuple[DomainDeepLink, ...]


@dataclass(frozen=True, slots=True)
class TenantLocationFinancialAnalysis:  # pylint: disable=too-many-instance-attributes
    """Full Phase 3 analysis contract."""

    source: str
    degraded: bool
    degraded_reason: str | None
    consensus_status: ConsensusStatus
    ensemble_risk_score: Decimal
    primary_bottleneck: str
    recommended_disposition: str
    escalate_noul: Decimal
    envelope_sha256: str
    tenant_analysis: LocationAnalysisSlice
    site_analyses: tuple[LocationAnalysisSlice, ...]
    insights: tuple[FinancialInsightItem, ...]
    alerts: tuple[InferredAlert, ...]


def _fmt_money_tuple(items: Sequence[TriageMoneyInput]) -> str:
    if not items:
        return "0.00"
    return ", ".join(f"{m.amount} {m.currency}" for m in items)


def _site_severity(rows: Sequence[TriageCoverPlaceInput], bought_ahead_count: int) -> Decimal:
    stock_outs = sum(1 for r in rows if r.status == "stock_out")
    at_risk = sum(1 for r in rows if r.status == "at_risk")
    excess = sum(1 for r in rows if r.status == "excess")
    return Decimal(stock_outs * 10 + at_risk * 4 + excess * 2 + bought_ahead_count * 3)


def _build_tenant_passage(snapshot: TriageSnapshotInput, tenant_name: str) -> str:
    """Compile the bounded FinSentQwen passage for the overall tenant horizon."""
    flagged_ppv = [g for g in snapshot.ppv_groups if g.flagged]
    ppv_note = (
        f"{len(flagged_ppv)} groups breached PPV tolerance ({snapshot.ppv_tolerance_pct or 'n/a'}%)"
        if flagged_ppv
        else "All supplier receipts within PPV tolerance"
    )
    waste_note = (
        ", ".join(
            f"{r.currency}: {r.rate_pct}% vs {r.target_pct}% target ({'ABOVE' if r.above_target else 'ok'})"
            for r in snapshot.waste_rates
            if r.rate_pct is not None
        )
        or "within target"
    )
    rec_str = "; ".join(f"{m.amount} {m.currency}" for m in snapshot.received_money) or "0.00"
    con_str = "; ".join(f"{m.amount} {m.currency}" for m in snapshot.consumed_money) or "0.00"

    return (
        f"Financial & Inventory Report for {tenant_name} covering {snapshot.start.isoformat()} to "
        f"{snapshot.end.isoformat()} (prior {snapshot.previous_start.isoformat()} to "
        f"{snapshot.previous_end.isoformat()}).\n"
        f"1. Financial Performance: Received spend {rec_str}. Consumed cost {con_str}. {ppv_note}.\n"
        f"2. Demand & Velocity: {snapshot.total_places} tracked item-locations; "
        f"best-price supplier opportunities on {snapshot.best_prices_count} items.\n"
        f"3. Operations & Stock Cover: stock_out={snapshot.stock_out_places}, at_risk={snapshot.at_risk_places}, "
        f"excess={snapshot.excess_places} holding {_fmt_money_tuple(snapshot.excess_value)}. Waste: {waste_note}.\n"
        f"4. Outlook & Expiry: {snapshot.expired_lots} expired lots, {snapshot.expiring_lots} expiring lots "
        f"valued at {_fmt_money_tuple(snapshot.expiring_money)}."
    )[:_MAX_FINQWEN_CHARS]


def _compile_single_site_passage(
    *,
    site_id: UUID,
    rows: list[TriageCoverPlaceInput],
    snapshot: TriageSnapshotInput,
    aliases: ScopeRefAliasTable,
    tenant_name: str,
) -> CompiledSitePassage:
    """Compile one FinSentQwen passage and severity score for a single site."""
    first = rows[0]
    alias = aliases.site_to_alias[site_id]
    site_comps = [c for c in snapshot.comparisons if c.site_id == site_id and (c.overbuy or c.over_cost)]
    flagged_rows = (
        [r for r in rows if r.status == "stock_out"]
        + [r for r in rows if r.status == "at_risk"]
        + [r for r in rows if r.status == "excess"]
    )
    top_issues = [
        f"{aliases.item_to_alias.get(r.item_id, r.item_code)}({r.item_code}) at "
        f"{r.barn_code} is {r.status.upper()} (on_hand={r.on_hand} {r.quantity_uom}, "
        f"dd={r.daily_demand}, cov={r.cover_days or 0}d vs {r.min_days}-{r.max_days}d)"
        for r in flagged_rows[:4]
    ]
    comp_notes = [
        f"PO {c.po_number} for {aliases.item_to_alias.get(c.item_id, c.item_code)}({c.item_code}) "
        f"overbuy={c.overbuy}, over_cost={c.over_cost}"
        for c in site_comps[:3]
    ]
    counts_by_status = (
        f"{sum(1 for r in rows if r.status == 'stock_out')} stock-out, "
        f"{sum(1 for r in rows if r.status == 'at_risk')} at-risk, "
        f"{sum(1 for r in rows if r.status == 'excess')} excess"
    )
    site_text = (
        f"Site Report [{alias}] {first.site_name} ({first.site_code}) from {snapshot.start} to {snapshot.end}.\n"
        f"1. Operations: {len(rows)} locations ({counts_by_status}).\n"
        f"2. Key Signals: {'; '.join(top_issues) if top_issues else 'All bins within cover band.'}\n"
        f"3. Procurement: {'; '.join(comp_notes) if comp_notes else 'No bought-ahead flags.'}"
    )[:_MAX_FINQWEN_CHARS]
    return CompiledSitePassage(
        site_id=site_id,
        site_code=first.site_code,
        site_name=first.site_name,
        alias=alias,
        company_label=f"{tenant_name} — {first.site_name} ({first.site_code})",
        passage_text=site_text,
        severity_score=_site_severity(rows, len(site_comps)),
    )


def _build_site_passages(
    snapshot: TriageSnapshotInput,
    aliases: ScopeRefAliasTable,
    tenant_name: str,
) -> list[CompiledSitePassage]:
    """Compile sorted per-site FinSentQwen passages using ordinal aliases."""
    by_site: dict[UUID, list[TriageCoverPlaceInput]] = {}
    for row in snapshot.cover_rows:
        by_site.setdefault(row.site_id, []).append(row)

    site_passages = [
        _compile_single_site_passage(
            site_id=site_id,
            rows=rows,
            snapshot=snapshot,
            aliases=aliases,
            tenant_name=tenant_name,
        )
        for site_id, rows in by_site.items()
    ]
    site_passages.sort(key=lambda s: (-s.severity_score, s.site_code))
    return site_passages


def compile_tenant_and_site_passages(
    snapshot: TriageSnapshotInput,
    *,
    tenant_name: str = "Organization",
) -> CompiledPassages:
    """Compile bounded <=2,600-char FinSentQwen slices and <=20,000-char Kev state using ordinal aliases."""
    aliases = anonymize_scope_refs(
        [*(r.site_id for r in snapshot.cover_rows), *(c.site_id for c in snapshot.comparisons)],
        [*(r.item_id for r in snapshot.cover_rows), *(c.item_id for c in snapshot.comparisons)],
    )
    tenant_text = _build_tenant_passage(snapshot, tenant_name)
    site_passages = _build_site_passages(snapshot, aliases, tenant_name)

    parts: list[str] = [tenant_text]
    used_chars = len(tenant_text)
    kev_site_aliases: list[str] = []
    for sp in site_passages:
        addition = f"\n\n{sp.passage_text}"
        if used_chars + len(addition) > _MAX_KEV_CHARS:
            break
        parts.append(sp.passage_text)
        used_chars += len(addition)
        kev_site_aliases.append(sp.alias)
    combined = "\n\n".join(parts)[:_MAX_KEV_CHARS]

    digest_input = json.dumps(
        {"tenant": tenant_text, "sites": [(s.alias, s.passage_text) for s in site_passages]},
        sort_keys=True,
    )
    envelope_sha256 = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()

    return CompiledPassages(
        tenant_company=f"{tenant_name} (Organization Horizon)",
        tenant_passage=tenant_text,
        site_passages=tuple(site_passages),
        kev_site_aliases=tuple(kev_site_aliases),
        combined_kev_state=combined,
        aliases=aliases,
        authorized_site_ids=frozenset(aliases.site_to_alias.keys()),
        authorized_item_ids=frozenset(aliases.item_to_alias.keys()),
        envelope_sha256=envelope_sha256,
    )


def build_phase3_kev_questions(
    site_aliases: Sequence[str],
    *,
    compliance_enabled: bool,
) -> dict[str, DomainQuestionSpec]:
    """Build Kev Phase 3 questions including per-site ``distress_site_{alias}`` noul gates."""
    base = build_dashboard_triage_questions(cost_visible=True, compliance_enabled=compliance_enabled)
    out: dict[str, DomainQuestionSpec] = {
        k: v for k, v in base.items() if isinstance(v, (DomainChoiceQuestion, DomainNoulQuestion))
    }
    for alias in site_aliases:
        out[f"distress_site_{alias}"] = DomainNoulQuestion(
            instructions=(
                f"Does site {alias} exhibit stock-outs, high excess capital, PPV breaches, or waste/expiry "
                "anomalies warranting deep FinSentQwen-14B financial inspection?"
            )
        )
    return out


def _make_aspect(aspect: AspectName, p_pos: Decimal, p_neg: Decimal, p_none: Decimal) -> DomainAspectScore:
    triples: tuple[tuple[SentimentLabel, Decimal], ...] = (
        ("positive", p_pos.quantize(Decimal("0.0001"))),
        ("negative", p_neg.quantize(Decimal("0.0001"))),
        ("no signal", p_none.quantize(Decimal("0.0001"))),
    )
    winner, conf = max(triples, key=lambda pair: pair[1])
    return DomainAspectScore(
        aspect=aspect,
        label=winner,
        prob_positive=triples[0][1],
        prob_negative=triples[1][1],
        prob_no_signal=triples[2][1],
        confidence=conf,
    )


def deterministic_aspect_scores_from_kpis(snapshot: TriageSnapshotInput) -> dict[AspectName, DomainAspectScore]:
    """Pure Decimal rule-based fallback for the 5 financial aspects when FinSentQwen is offline."""
    ppv_bad = any(g.flagged for g in snapshot.ppv_groups)
    waste_bad = any(r.above_target for r in snapshot.waste_rates)
    ops_bad = snapshot.stock_out_places > 0 or snapshot.at_risk_places > 0
    exp_bad = snapshot.compliance_enabled and snapshot.expired_lots > 0

    fin = (
        _make_aspect("financial performance", Decimal("0.1500"), Decimal("0.7200"), Decimal("0.1300"))
        if (ppv_bad or snapshot.excess_places > 2)
        else _make_aspect("financial performance", Decimal("0.6800"), Decimal("0.1600"), Decimal("0.1600"))
    )
    dem = (
        _make_aspect("demand and commercial traction", Decimal("0.3000"), Decimal("0.4500"), Decimal("0.2500"))
        if any(c.overbuy for c in snapshot.comparisons)
        else _make_aspect("demand and commercial traction", Decimal("0.6500"), Decimal("0.1500"), Decimal("0.2000"))
    )
    ops = (
        _make_aspect("operations, supply, and capacity", Decimal("0.1200"), Decimal("0.7800"), Decimal("0.1000"))
        if ops_bad
        else _make_aspect("operations, supply, and capacity", Decimal("0.7200"), Decimal("0.1400"), Decimal("0.1400"))
    )
    out = (
        _make_aspect("outlook and expectations", Decimal("0.1500"), Decimal("0.7000"), Decimal("0.1500"))
        if (waste_bad or exp_bad)
        else _make_aspect("outlook and expectations", Decimal("0.6600"), Decimal("0.1600"), Decimal("0.1800"))
    )
    avg_neg = ((fin.prob_negative + dem.prob_negative + ops.prob_negative + out.prob_negative) / Decimal("4")).quantize(
        Decimal("0.0001")
    )
    avg_pos = ((fin.prob_positive + dem.prob_positive + ops.prob_positive + out.prob_positive) / Decimal("4")).quantize(
        Decimal("0.0001")
    )
    avg_none = max(_ZERO, (_ONE - avg_neg - avg_pos).quantize(Decimal("0.0001")))
    overall = _make_aspect("overall company sentiment", avg_pos, avg_neg, avg_none)
    return {
        "financial performance": fin,
        "demand and commercial traction": dem,
        "operations, supply, and capacity": ops,
        "outlook and expectations": out,
        "overall company sentiment": overall,
    }


def deterministic_site_distress_ranking(compiled: CompiledPassages, *, max_sites: int = 3) -> list[CompiledSitePassage]:
    """Select top distressed sites when Kev-0.8B is unavailable."""
    distressed = [s for s in compiled.site_passages if s.severity_score > _ZERO]
    return distressed[:max_sites]


def _slice_health(aspects: Mapping[AspectName, DomainAspectScore]) -> HealthStatus:
    worst_neg = max(a.prob_negative for a in aspects.values())
    if worst_neg >= Decimal("0.65"):
        return "critical"
    if worst_neg >= Decimal("0.40"):
        return "watch"
    return "healthy"


def _consensus_from_scores(worst_finqwen_neg: Decimal, escalate_noul: Decimal) -> tuple[Decimal, ConsensusStatus]:
    risk = (Decimal("0.60") * worst_finqwen_neg + Decimal("0.40") * escalate_noul).quantize(Decimal("0.0001"))
    divergence = abs(worst_finqwen_neg - escalate_noul)
    if worst_finqwen_neg >= Decimal("0.65") and escalate_noul >= Decimal("0.65"):
        status: ConsensusStatus = "confirmed_critical"
    elif divergence > Decimal("0.40"):
        status = "divergent_watch"
    elif risk >= Decimal("0.50"):
        status = "confirmed_warning"
    else:
        status = "healthy"
    return risk, status


def _deterministic_bottleneck(snapshot: TriageSnapshotInput) -> tuple[str, str, Decimal]:
    if snapshot.stock_out_places > 0 or snapshot.at_risk_places > 0:
        return "stock_out", "approve_replenishment_or_expedite_po", Decimal("0.7500")
    if snapshot.compliance_enabled and snapshot.expired_lots > 0:
        return "expiring", "prioritize_fefo_or_count_audit", Decimal("0.7500")
    if any(r.above_target for r in snapshot.waste_rates):
        return "waste_rate", "prioritize_fefo_or_count_audit", Decimal("0.7000")
    if any(g.flagged for g in snapshot.ppv_groups):
        return "ppv", "renegotiate_or_switch_supplier", Decimal("0.7000")
    if snapshot.excess_places > 0:
        return "excess", "transfer_from_excess_site", Decimal("0.6500")
    return "none", "no_intervention_needed", Decimal("0.1500")


_TIER_METADATA: Mapping[tuple[bool, bool], tuple[str, bool, str | None]] = {
    (True, True): ("finsentqwen-14b+kev-0.8b", False, None),
    (False, True): ("kev-0.8b+deterministic", True, "finsentqwen_unavailable"),
    (True, False): ("finsentqwen-14b+deterministic", True, "kev_unavailable"),
    (False, False): ("deterministic_fallback", True, "ai_models_unavailable"),
}


def _build_site_slices(
    snapshot: TriageSnapshotInput,
    compiled: CompiledPassages,
    site_finqwen: Mapping[UUID, Mapping[str, DomainAspectScore]],
) -> tuple[LocationAnalysisSlice, ...]:
    """Build per-site sentiment slices from FinSentQwen results or distressed fallback."""
    site_slices: list[LocationAnalysisSlice] = []
    for sp in compiled.site_passages:
        raw_site = site_finqwen.get(sp.site_id)
        if raw_site is not None and len(raw_site) == len(ASPECT_ORDER):
            try:
                s_aspects = {name: raw_site[name] for name in ASPECT_ORDER}
            except KeyError:
                s_aspects = deterministic_aspect_scores_from_kpis(snapshot)
        elif sp.severity_score > _ZERO:
            s_aspects = deterministic_aspect_scores_from_kpis(snapshot)
        else:
            continue
        site_slices.append(
            LocationAnalysisSlice(
                site_id=sp.site_id,
                site_code=sp.site_code,
                site_name=sp.site_name,
                health_status=_slice_health(s_aspects),
                overall_sentiment=s_aspects["overall company sentiment"],
                aspects=tuple(s_aspects[name] for name in ASPECT_ORDER[:4]),
                executive_summary=f"Site {sp.site_code} ({sp.site_name}) severity score {sp.severity_score}.",
            )
        )
    return tuple(site_slices)


def _build_financial_insights(
    snapshot: TriageSnapshotInput,
    t_aspects: Mapping[AspectName, DomainAspectScore],
) -> tuple[FinancialInsightItem, ...]:
    """Build grounded financial insight items from snapshot KPI signals."""
    fin_aspect = t_aspects["financial performance"]
    insights: list[FinancialInsightItem] = []
    if snapshot.excess_places > 0:
        insights.append(
            FinancialInsightItem(
                insight_id="ins-working-capital-excess",
                category="working_capital",
                aspect="financial performance",
                sentiment=fin_aspect.label,
                confidence=fin_aspect.confidence,
                site_id=None,
                site_code=None,
                headline=f"{snapshot.excess_places} locations holding excess inventory",
                narrative=f"Excess capital tied up: {_fmt_money_tuple(snapshot.excess_value)}.",
                impact_money=snapshot.excess_value or None,
                supporting_metrics={"excess_places": str(snapshot.excess_places)},
            )
        )
    flagged_ppv = [g for g in snapshot.ppv_groups if g.flagged]
    if flagged_ppv:
        insights.append(
            FinancialInsightItem(
                insight_id="ins-procurement-ppv",
                category="procurement_ppv",
                aspect="financial performance",
                sentiment=fin_aspect.label,
                confidence=fin_aspect.confidence,
                site_id=None,
                site_code=None,
                headline=f"{len(flagged_ppv)} supplier groups breached PPV tolerance",
                narrative="Purchase price variance exceeded configured tolerance.",
                impact_money=tuple(TriageMoneyInput(currency=g.currency, amount=g.variance) for g in flagged_ppv),
                supporting_metrics={"flagged_groups": str(len(flagged_ppv))},
            )
        )
    return tuple(insights)


def _build_inferred_alerts(
    snapshot: TriageSnapshotInput,
    t_aspects: Mapping[AspectName, DomainAspectScore],
    ensemble_risk: Decimal,
) -> tuple[InferredAlert, ...]:
    """Build actionable corroborated alerts aligned with ``insightsTriage.ts`` guidance keys."""
    alerts: list[InferredAlert] = []
    ops_neg = t_aspects["operations, supply, and capacity"].prob_negative
    out_neg = t_aspects["outlook and expectations"].prob_negative
    for idx, row in enumerate([r for r in snapshot.cover_rows if r.status in {"stock_out", "at_risk"}][:3]):
        alerts.append(
            InferredAlert(
                alert_id=f"alt-cover-{idx + 1}",
                severity="critical" if row.status == "stock_out" else "warning",
                category="stockout_imminent",
                guidance_key="stock_out" if row.status == "stock_out" else "at_risk",
                aspect="operations, supply, and capacity",
                aspect_prob_negative=ops_neg,
                confidence=ensemble_risk,
                site_id=row.site_id,
                site_code=row.site_code,
                item_id=row.item_id,
                item_code=row.item_code,
                title=f"{row.item_code} {row.status.replace('_', ' ')} at {row.site_code}",
                explanation=(
                    f"On hand {row.on_hand} {row.quantity_uom}, cover {row.cover_days or 0}d vs {row.min_days}d min."
                ),
                recommended_action="Review replenishment drafts or initiate an inter-site transfer.",
                exposure_money=None,
                deep_links=(
                    DomainDeepLink(
                        href=f"/insights/stock?site_id={row.site_id}&item_id={row.item_id}", label_key="primary"
                    ),
                    DomainDeepLink(href=f"/replenishment?item_id={row.item_id}", label_key="replenishment"),
                ),
            )
        )
    if snapshot.compliance_enabled and (snapshot.expired_lots > 0 or snapshot.expiring_lots > 0):
        alerts.append(
            InferredAlert(
                alert_id="alt-expiry-risk",
                severity="critical" if snapshot.expired_lots > 0 else "warning",
                category="expiry_writeoff_risk",
                guidance_key="expiring",
                aspect="outlook and expectations",
                aspect_prob_negative=out_neg,
                confidence=ensemble_risk,
                site_id=None,
                site_code=None,
                item_id=None,
                item_code=None,
                title=f"{snapshot.expired_lots} expired and {snapshot.expiring_lots} expiring lots",
                explanation="Lots nearing or past expiry require FEFO consumption or quarantine review.",
                recommended_action="Audit FEFO dispatch sequence on expiring lots.",
                exposure_money=snapshot.expiring_money or None,
                deep_links=(
                    DomainDeepLink(href="/insights/expiry", label_key="primary"),
                    DomainDeepLink(href="/compliance", label_key="secondary"),
                ),
            )
        )
    if any(r.above_target for r in snapshot.waste_rates):
        alerts.append(
            InferredAlert(
                alert_id="alt-waste-spike",
                severity="warning",
                category="waste_spike",
                guidance_key="waste_rate",
                aspect="outlook and expectations",
                aspect_prob_negative=out_neg,
                confidence=ensemble_risk,
                site_id=None,
                site_code=None,
                item_id=None,
                item_code=None,
                title="Waste rate exceeds configured target",
                explanation="Shrinkage/waste exceeded target percentage over the selected window.",
                recommended_action="Review waste reasons and schedule physical count verification.",
                exposure_money=tuple(
                    TriageMoneyInput(currency=m.currency, amount=m.amount) for m in snapshot.waste_money
                )
                or None,
                deep_links=(
                    DomainDeepLink(href="/insights/waste", label_key="primary"),
                    DomainDeepLink(href="/counts", label_key="secondary"),
                ),
            )
        )
    return tuple(alerts)


def _build_tenant_slice(
    t_aspects: Mapping[AspectName, DomainAspectScore],
    *,
    consensus_status: ConsensusStatus,
    ensemble_risk: Decimal,
    bottleneck: str,
    disposition: str,
) -> LocationAnalysisSlice:
    """Build the tenant-level sentiment slice."""
    return LocationAnalysisSlice(
        site_id=None,
        site_code=None,
        site_name=None,
        health_status=_slice_health(t_aspects),
        overall_sentiment=t_aspects["overall company sentiment"],
        aspects=tuple(t_aspects[name] for name in ASPECT_ORDER[:4]),
        executive_summary=(
            f"Consensus={consensus_status} (risk={ensemble_risk}). Primary bottleneck={bottleneck}; "
            f"recommended={disposition}."
        ),
    )


def _resolve_kev_signals(
    snapshot: TriageSnapshotInput,
    *,
    kev_bottleneck: str | None,
    kev_disposition: str | None,
    kev_escalate_noul: Decimal | None,
) -> tuple[bool, str, str, Decimal]:
    """Return ``(kev_ok, bottleneck, disposition, escalate_noul)`` using deterministic fallback when absent."""
    det_b, det_d, det_esc = _deterministic_bottleneck(snapshot)
    kev_ok = kev_bottleneck is not None and kev_disposition is not None and kev_escalate_noul is not None
    return (
        kev_ok,
        kev_bottleneck if kev_ok and kev_bottleneck is not None else det_b,
        kev_disposition if kev_ok and kev_disposition is not None else det_d,
        (kev_escalate_noul if kev_ok and kev_escalate_noul is not None else det_esc).quantize(Decimal("0.0001")),
    )


def _resolve_tenant_aspects(
    snapshot: TriageSnapshotInput,
    tenant_finqwen: Mapping[str, DomainAspectScore] | None,
) -> tuple[bool, dict[AspectName, DomainAspectScore]]:
    """Return ``(finqwen_ok, aspect_scores)`` with deterministic KPI fallback when FinSentQwen is absent."""
    if tenant_finqwen is not None and len(tenant_finqwen) == len(ASPECT_ORDER):
        try:
            return True, {name: tenant_finqwen[name] for name in ASPECT_ORDER}
        except KeyError:
            return False, deterministic_aspect_scores_from_kpis(snapshot)
    return False, deterministic_aspect_scores_from_kpis(snapshot)


def synthesize_ensemble_analysis(  # pylint: disable=too-many-arguments
    snapshot: TriageSnapshotInput,
    compiled: CompiledPassages,
    *,
    tenant_finqwen: Mapping[str, DomainAspectScore] | None,
    site_finqwen: Mapping[UUID, Mapping[str, DomainAspectScore]],
    kev_bottleneck: str | None,
    kev_disposition: str | None,
    kev_escalate_noul: Decimal | None,
) -> TenantLocationFinancialAnalysis:
    """Combine FinSentQwen-14B + Kev-0.8B across all 4 model-availability tiers."""
    finqwen_ok, t_aspects = _resolve_tenant_aspects(snapshot, tenant_finqwen)
    kev_ok, bottleneck, disposition, escalate = _resolve_kev_signals(
        snapshot,
        kev_bottleneck=kev_bottleneck,
        kev_disposition=kev_disposition,
        kev_escalate_noul=kev_escalate_noul,
    )
    ensemble_risk, consensus_status = _consensus_from_scores(max(a.prob_negative for a in t_aspects.values()), escalate)

    return TenantLocationFinancialAnalysis(
        source=_TIER_METADATA[(finqwen_ok, kev_ok)][0],
        degraded=_TIER_METADATA[(finqwen_ok, kev_ok)][1],
        degraded_reason=_TIER_METADATA[(finqwen_ok, kev_ok)][2],
        consensus_status=consensus_status,
        ensemble_risk_score=ensemble_risk,
        primary_bottleneck=bottleneck,
        recommended_disposition=disposition,
        escalate_noul=escalate,
        envelope_sha256=compiled.envelope_sha256,
        tenant_analysis=_build_tenant_slice(
            t_aspects,
            consensus_status=consensus_status,
            ensemble_risk=ensemble_risk,
            bottleneck=bottleneck,
            disposition=disposition,
        ),
        site_analyses=_build_site_slices(snapshot, compiled, site_finqwen),
        insights=_build_financial_insights(snapshot, t_aspects),
        alerts=_build_inferred_alerts(snapshot, t_aspects, ensemble_risk),
    )


def verify_analysis_against_facts(
    analysis: TenantLocationFinancialAnalysis,
    *,
    authorized_site_ids: frozenset[UUID],
    authorized_item_ids: frozenset[UUID],
) -> None:
    """Post-inference fact & scope guardrail: fail closed on out-of-scope entities or invalid probs."""
    for s in analysis.site_analyses:
        if s.site_id is not None and s.site_id not in authorized_site_ids:
            msg = f"Guardrail violation: site slice cites out-of-scope site_id {s.site_id}"
            raise ValueError(msg)
    for ins in analysis.insights:
        if ins.site_id is not None and ins.site_id not in authorized_site_ids:
            msg = f"Guardrail violation: insight {ins.insight_id} cites out-of-scope site_id {ins.site_id}"
            raise ValueError(msg)
    for alert in analysis.alerts:
        if alert.site_id is not None and alert.site_id not in authorized_site_ids:
            msg = f"Guardrail violation: alert {alert.alert_id} cites out-of-scope site_id {alert.site_id}"
            raise ValueError(msg)
        if alert.item_id is not None and alert.item_id not in authorized_item_ids:
            msg = f"Guardrail violation: alert {alert.alert_id} cites unknown item_id {alert.item_id}"
            raise ValueError(msg)
    probs_sum = sum((a.prob_positive + a.prob_negative + a.prob_no_signal) for a in analysis.tenant_analysis.aspects)
    if probs_sum <= _ZERO:
        msg = "Guardrail violation: invalid aspect probability distribution"
        raise ValueError(msg)
