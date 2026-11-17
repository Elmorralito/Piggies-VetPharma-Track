"""Pure domain verbalizer, question builder, and deterministic fallback for Insights AI triage."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

_ZERO = Decimal("0")
_ONE = Decimal("1")

HealthStatus = Literal["critical", "watch", "healthy"]
DeepLinkLabelKey = Literal["primary", "secondary", "replenishment", "admin"]


@dataclass(frozen=True, slots=True)
class DomainChoiceQuestion:
    """Domain-level choice question specification."""

    instructions: str
    criteria: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class DomainNoulQuestion:
    """Domain-level binary noul question specification."""

    instructions: str


@dataclass(frozen=True, slots=True)
class DomainScoreQuestion:
    """Domain-level scalar score question specification.

    ``criteria`` is the ordered unit-interval anchors Kev requires on the wire
    (``["0", "1"]``). Instructions keep the per-KPI meaning of each endpoint.
    """

    instructions: str
    criteria: Sequence[str] = ("0", "1")


DomainQuestionSpec = DomainChoiceQuestion | DomainNoulQuestion | DomainScoreQuestion


@dataclass(frozen=True, slots=True)
class TriageMoneyInput:
    """Currency-tagged monetary total (never summed across currencies)."""

    currency: str
    amount: Decimal


@dataclass(frozen=True, slots=True)
class TriageMoneyDeltaInput:
    """Currency-tagged monetary movement against the previous period."""

    currency: str
    amount: Decimal
    previous: Decimal
    change_pct: Decimal | None


@dataclass(frozen=True, slots=True)
class TriageCoverPlaceInput:  # pylint: disable=too-many-instance-attributes
    """Scoped item-location cover status row."""

    site_id: UUID
    site_code: str
    site_name: str
    barn_id: UUID
    barn_code: str
    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    status: str
    on_hand: Decimal
    daily_demand: Decimal
    cover_days: Decimal | None
    min_days: Decimal
    max_days: Decimal


@dataclass(frozen=True, slots=True)
class TriageWasteRateInput:
    """Waste rate against target percentage for one currency."""

    currency: str
    rate_pct: Decimal | None
    target_pct: Decimal
    above_target: bool


@dataclass(frozen=True, slots=True)
class TriagePpvInput:
    """Purchase price variance summary row."""

    group_name: str
    currency: str
    variance: Decimal
    variance_pct: Decimal | None
    flagged: bool


@dataclass(frozen=True, slots=True)
class TriageComparisonInput:  # pylint: disable=too-many-instance-attributes
    """PO line bought-ahead / over-cost signal."""

    po_number: str
    site_id: UUID
    site_code: str
    item_id: UUID
    item_code: str
    supplier_code: str
    overbuy: bool
    over_cost: bool
    on_hand_qty: Decimal
    received_qty: Decimal
    wasted_qty: Decimal


@dataclass(frozen=True, slots=True)
class TriageSnapshotInput:  # pylint: disable=too-many-instance-attributes
    """Pure domain snapshot compiled from scoped Insights reads."""

    start: date
    end: date
    previous_start: date
    previous_end: date
    cost_visible: bool
    compliance_enabled: bool
    stock_out_places: int
    at_risk_places: int
    excess_places: int
    total_places: int
    excess_value: tuple[TriageMoneyInput, ...]
    received_money: tuple[TriageMoneyDeltaInput, ...]
    consumed_money: tuple[TriageMoneyDeltaInput, ...]
    waste_movements: int
    waste_money: tuple[TriageMoneyDeltaInput, ...]
    waste_rates: tuple[TriageWasteRateInput, ...]
    expired_lots: int
    expiring_lots: int
    expiring_money: tuple[TriageMoneyInput, ...]
    ppv_tolerance_pct: Decimal | None
    ppv_groups: tuple[TriagePpvInput, ...]
    best_prices_count: int
    cover_rows: tuple[TriageCoverPlaceInput, ...]
    comparisons: tuple[TriageComparisonInput, ...]


@dataclass(frozen=True, slots=True)
class ScopeRefAliasTable:
    """Bidirectional ordinal mapping (``S1``, ``I1``) eliminating raw UUIDs from prompts."""

    site_to_alias: Mapping[UUID, str]
    alias_to_site: Mapping[str, UUID]
    item_to_alias: Mapping[UUID, str]
    alias_to_item: Mapping[str, UUID]


@dataclass(frozen=True, slots=True)
class TriageAspectScore:
    """Normalized 0..1 score for one operational/financial dimension."""

    aspect: str
    score: Decimal
    label: str


@dataclass(frozen=True, slots=True)
class TriageDeepLink:
    """Actionable UI route aligned with ``insightsTriage.ts``."""

    href: str
    label_key: DeepLinkLabelKey


@dataclass(frozen=True, slots=True)
class TriageAssessment:  # pylint: disable=too-many-instance-attributes
    """Output of Phase 1 AI evaluation or deterministic fallback."""

    source: str
    degraded: bool
    degraded_reason: str | None
    overall_health: HealthStatus
    primary_bottleneck: str
    bottleneck_confidence: Decimal
    recommended_disposition: str
    escalate_noul: Decimal
    aspects: tuple[TriageAspectScore, ...]
    deep_links: tuple[TriageDeepLink, ...]


def anonymize_scope_refs(
    site_ids: Sequence[UUID],
    item_ids: Sequence[UUID],
) -> ScopeRefAliasTable:
    """Map unique site and item UUIDs deterministically to ``S1..Sn`` and ``I1..In``."""
    unique_sites = sorted({sid for sid in site_ids}, key=str)
    unique_items = sorted({iid for iid in item_ids}, key=str)
    site_to_alias = {sid: f"S{idx + 1}" for idx, sid in enumerate(unique_sites)}
    alias_to_site = {alias: sid for sid, alias in site_to_alias.items()}
    item_to_alias = {iid: f"I{idx + 1}" for idx, iid in enumerate(unique_items)}
    alias_to_item = {alias: iid for iid, alias in item_to_alias.items()}
    return ScopeRefAliasTable(
        site_to_alias=site_to_alias,
        alias_to_site=alias_to_site,
        item_to_alias=item_to_alias,
        alias_to_item=alias_to_item,
    )


def _fmt_money(items: Sequence[TriageMoneyInput]) -> str:
    if not items:
        return "none"
    return ", ".join(f"{row.amount} {row.currency}" for row in items)


def _fmt_money_deltas(items: Sequence[TriageMoneyDeltaInput]) -> str:
    if not items:
        return "none"
    parts: list[str] = []
    for row in items:
        chg = f" ({row.change_pct:+.1f}% vs {row.previous} {row.currency})" if row.change_pct is not None else ""
        parts.append(f"{row.amount} {row.currency}{chg}")
    return "; ".join(parts)


def compile_overview_triage_state(
    snapshot: TriageSnapshotInput,
    *,
    max_chars: int = 2400,
) -> tuple[str, ScopeRefAliasTable]:
    """Compile a bounded <=650-token English summary without raw UUIDs or hidden cost fields."""
    aliases = anonymize_scope_refs(
        [*(row.site_id for row in snapshot.cover_rows), *(c.site_id for c in snapshot.comparisons)],
        [*(row.item_id for row in snapshot.cover_rows), *(c.item_id for c in snapshot.comparisons)],
    )

    lines: list[str] = [
        f"Window: {snapshot.start.isoformat()}..{snapshot.end.isoformat()} "
        f"(prior {snapshot.previous_start.isoformat()}..{snapshot.previous_end.isoformat()}).",
        f"Cover places ({snapshot.total_places} total): stock_out={snapshot.stock_out_places}, "
        f"at_risk={snapshot.at_risk_places}, excess={snapshot.excess_places}.",
    ]

    if snapshot.cost_visible:
        lines.append(
            f"Financials: received={_fmt_money_deltas(snapshot.received_money)}; "
            f"consumed={_fmt_money_deltas(snapshot.consumed_money)}; "
            f"excess_val={_fmt_money(snapshot.excess_value)}."
        )
        flagged_ppv = [row for row in snapshot.ppv_groups if row.flagged]
        tol = f"{snapshot.ppv_tolerance_pct}%" if snapshot.ppv_tolerance_pct is not None else "n/a"
        lines.append(
            f"Procurement PPV (tol={tol}): {len(flagged_ppv)} flagged of {len(snapshot.ppv_groups)} groups; "
            f"best_price_opportunities={snapshot.best_prices_count}."
        )
    else:
        lines.append("Financials: cost details restricted by caller permissions.")

    waste_rate_notes = [
        f"{r.currency}={r.rate_pct}% vs {r.target_pct}% ({'ABOVE' if r.above_target else 'ok'})"
        for r in snapshot.waste_rates
        if r.rate_pct is not None
    ]
    if snapshot.cost_visible:
        lines.append(
            f"Waste: {snapshot.waste_movements} movements, total={_fmt_money_deltas(snapshot.waste_money)}, "
            f"rates=[{'; '.join(waste_rate_notes) or 'within_target'}]."
        )
    else:
        lines.append(f"Waste: {snapshot.waste_movements} movements recorded.")

    if snapshot.compliance_enabled:
        if snapshot.cost_visible:
            lines.append(
                f"Expiry: expired_lots={snapshot.expired_lots}, expiring_lots={snapshot.expiring_lots}, "
                f"expiring_val={_fmt_money(snapshot.expiring_money)}."
            )
        else:
            lines.append(f"Expiry: expired_lots={snapshot.expired_lots}, expiring_lots={snapshot.expiring_lots}.")

    priority_cover = [r for r in snapshot.cover_rows if r.status in {"stock_out", "at_risk", "excess"}][:5]
    if priority_cover:
        cover_notes = [
            f"{aliases.site_to_alias.get(r.site_id, r.site_code)}/"
            f"{aliases.item_to_alias.get(r.item_id, r.item_code)}({r.item_code}):"
            f"{r.status}(oh={r.on_hand},dd={r.daily_demand},cov={r.cover_days or 0}d)"
            for r in priority_cover
        ]
        lines.append("Top cover flags: " + "; ".join(cover_notes))

    flagged_comps = [c for c in snapshot.comparisons if c.overbuy or c.over_cost][:4]
    if flagged_comps:
        comp_notes = [
            f"{aliases.site_to_alias.get(c.site_id, c.site_code)}/"
            f"{aliases.item_to_alias.get(c.item_id, c.item_code)} "
            f"PO={c.po_number}(overbuy={c.overbuy},over_cost={c.over_cost if snapshot.cost_visible else 'masked'},"
            f"oh={c.on_hand_qty}/{c.received_qty})"
            for c in flagged_comps
        ]
        lines.append("Bought-ahead flags: " + "; ".join(comp_notes))

    state = "\n".join(lines)
    return state[:max_chars], aliases


def build_dashboard_triage_questions(
    *,
    cost_visible: bool,
    compliance_enabled: bool,
) -> dict[str, DomainQuestionSpec]:
    """Construct Kev System One questions gated by caller cost & compliance flags."""
    bottleneck_criteria: dict[str, str] = {
        "stock_out": "Active stock-outs or imminent at-risk days of cover",
        "excess": "Excess working capital or stock above max cover days",
        "waste_rate": "Shrinkage and waste movements or rate above target",
        "bought_ahead": "Overbought PO lines sitting unconsumed",
        "none": "All metrics operating within normal thresholds",
    }
    if cost_visible:
        bottleneck_criteria["ppv"] = "Unfavorable Purchase Price Variance above tolerance"
    if compliance_enabled:
        bottleneck_criteria["expiring"] = "Expired lots on hand or near-expiry write-off risk"

    disposition_criteria: dict[str, str] = {
        "approve_replenishment_or_expedite_po": "Review pending replenishment drafts or expedite open POs",
        "transfer_from_excess_site": "Transfer stock from a site holding excess days of cover",
        "renegotiate_or_switch_supplier": "Audit supplier pricing or switch to best-price supplier",
        "prioritize_fefo_or_count_audit": "Prioritize FEFO consumption or open a physical bin count",
        "no_intervention_needed": "Continue routine monitoring",
    }

    questions: dict[str, DomainQuestionSpec] = {
        "operations_supply_capacity": DomainScoreQuestion(
            instructions="Score 0 (worst) to 1 (best) for stock cover, availability, and operational supply health."
        ),
        "demand_commercial": DomainScoreQuestion(
            instructions="Score 0 (worst) to 1 (best) for demand velocity and consumption balance."
        ),
        "outlook_expectations": DomainScoreQuestion(
            instructions="Score 0 (worst) to 1 (best) for near-term replenishment, waste, and expiry outlook."
        ),
        "overall_sentiment": DomainScoreQuestion(
            instructions="Score 0 (critical) to 1 (healthy) for overall operational inventory health."
        ),
        "primary_bottleneck": DomainChoiceQuestion(
            instructions="Which operational dimension is the primary bottleneck?",
            criteria=bottleneck_criteria,
        ),
        "recommended_disposition": DomainChoiceQuestion(
            instructions="What is the highest-leverage human action to address the bottleneck?",
            criteria=disposition_criteria,
        ),
        "escalate_to_director": DomainNoulQuestion(
            instructions=(
                "Does this view show severe stock-out, waste, or compliance risk requiring immediate escalation?"
            )
        ),
    }
    if cost_visible:
        questions["financial_performance"] = DomainScoreQuestion(
            instructions="Score 0 (worst) to 1 (best) for spend control, PPV discipline, and capital efficiency."
        )
    return questions


_STATIC_DEEP_LINKS: Mapping[str, tuple[TriageDeepLink, ...]] = {
    "stock_out": (
        TriageDeepLink(href="/insights/stock", label_key="primary"),
        TriageDeepLink(href="/replenishment", label_key="replenishment"),
    ),
    "excess": (
        TriageDeepLink(href="/insights/stock", label_key="primary"),
        TriageDeepLink(href="/transfers", label_key="secondary"),
    ),
    "waste_rate": (
        TriageDeepLink(href="/insights/waste", label_key="primary"),
        TriageDeepLink(href="/counts", label_key="secondary"),
    ),
}


def _deep_links_for_bottleneck(
    bottleneck: str,
    *,
    cost_visible: bool,
    compliance_enabled: bool,
) -> tuple[TriageDeepLink, ...]:
    links: tuple[TriageDeepLink, ...] = (TriageDeepLink(href="/insights/stock", label_key="primary"),)
    if bottleneck in _STATIC_DEEP_LINKS:
        links = _STATIC_DEEP_LINKS[bottleneck]
    elif bottleneck == "ppv" and cost_visible:
        links = (
            TriageDeepLink(href="/insights/purchasing", label_key="primary"),
            TriageDeepLink(href="/procurement", label_key="secondary"),
        )
    elif bottleneck == "expiring" and compliance_enabled:
        links = (
            TriageDeepLink(href="/insights/expiry", label_key="primary"),
            TriageDeepLink(href="/compliance", label_key="secondary"),
        )
    elif bottleneck == "bought_ahead":
        links = (
            TriageDeepLink(href="/insights/purchasing" if cost_visible else "/insights/stock", label_key="primary"),
            TriageDeepLink(href="/replenishment", label_key="replenishment"),
        )
    return links


def _health_from_signals(*, escalate_noul: Decimal, overall_score: Decimal, bottleneck: str) -> HealthStatus:
    if escalate_noul >= Decimal("0.65") or overall_score < Decimal("0.35"):
        return "critical"
    if bottleneck != "none" or escalate_noul >= Decimal("0.40") or overall_score < Decimal("0.65"):
        return "watch"
    return "healthy"


def _label_from_score(score: Decimal) -> str:
    if score < Decimal("0.35"):
        return "negative"
    if score >= Decimal("0.65"):
        return "positive"
    return "no signal"


def synthesize_kev_triage(
    snapshot: TriageSnapshotInput,
    *,
    choice_answers: Mapping[str, tuple[str, Decimal]],
    score_answers: Mapping[str, Decimal],
    noul_answers: Mapping[str, Decimal],
) -> TriageAssessment:
    """Convert validated Kev System One answers into a ``TriageAssessment``."""
    bottleneck, b_conf = choice_answers.get("primary_bottleneck", ("none", Decimal("0.5000")))
    if bottleneck == "ppv" and not snapshot.cost_visible:
        bottleneck = "none"
    if bottleneck == "expiring" and not snapshot.compliance_enabled:
        bottleneck = "none"

    disposition, _ = choice_answers.get("recommended_disposition", ("no_intervention_needed", Decimal("0.5000")))
    escalate = noul_answers.get("escalate_to_director", _ZERO)
    overall_score = score_answers.get("overall_sentiment", Decimal("0.5000"))

    aspect_keys: list[tuple[str, str]] = []
    if snapshot.cost_visible and "financial_performance" in score_answers:
        aspect_keys.append(("financial_performance", "financial performance"))
    aspect_keys.extend(
        [
            ("operations_supply_capacity", "operations, supply, and capacity"),
            ("demand_commercial", "demand and commercial traction"),
            ("outlook_expectations", "outlook and expectations"),
            ("overall_sentiment", "overall company sentiment"),
        ]
    )
    aspects = tuple(
        TriageAspectScore(
            aspect=label,
            score=score_answers.get(key, Decimal("0.5000")).quantize(Decimal("0.0001")),
            label=_label_from_score(score_answers.get(key, Decimal("0.5000"))),
        )
        for key, label in aspect_keys
    )

    return TriageAssessment(
        source="kev-0.8b",
        degraded=False,
        degraded_reason=None,
        overall_health=_health_from_signals(escalate_noul=escalate, overall_score=overall_score, bottleneck=bottleneck),
        primary_bottleneck=bottleneck,
        bottleneck_confidence=b_conf.quantize(Decimal("0.0001")),
        recommended_disposition=disposition,
        escalate_noul=escalate.quantize(Decimal("0.0001")),
        aspects=aspects,
        deep_links=_deep_links_for_bottleneck(
            bottleneck,
            cost_visible=snapshot.cost_visible,
            compliance_enabled=snapshot.compliance_enabled,
        ),
    )


def _fallback_bottleneck_and_disposition(
    snapshot: TriageSnapshotInput,
    *,
    waste_breached: bool,
    ppv_breached: bool,
    bought_ahead: bool,
    expiry_risk: bool,
) -> tuple[str, str, Decimal]:
    """Select deterministic primary bottleneck, disposition, and confidence."""
    rules: tuple[tuple[bool, tuple[str, str, Decimal]], ...] = (
        (
            snapshot.stock_out_places > 0 or snapshot.at_risk_places > 0,
            (
                "stock_out",
                "approve_replenishment_or_expedite_po",
                Decimal("0.8500") if snapshot.stock_out_places > 0 else Decimal("0.7000"),
            ),
        ),
        (expiry_risk and snapshot.expired_lots > 0, ("expiring", "prioritize_fefo_or_count_audit", Decimal("0.8000"))),
        (waste_breached, ("waste_rate", "prioritize_fefo_or_count_audit", Decimal("0.7500"))),
        (ppv_breached, ("ppv", "renegotiate_or_switch_supplier", Decimal("0.7500"))),
        (snapshot.excess_places > 0, ("excess", "transfer_from_excess_site", Decimal("0.7000"))),
        (bought_ahead, ("bought_ahead", "approve_replenishment_or_expedite_po", Decimal("0.6500"))),
        (expiry_risk, ("expiring", "prioritize_fefo_or_count_audit", Decimal("0.6500"))),
    )
    for matched, outcome in rules:
        if matched:
            return outcome
    return "none", "no_intervention_needed", Decimal("0.8000")


def _fallback_aspect_scores(
    snapshot: TriageSnapshotInput,
    *,
    waste_breached: bool,
    ppv_breached: bool,
    bought_ahead: bool,
) -> tuple[Decimal, tuple[TriageAspectScore, ...]]:
    """Compute overall score and per-aspect scores for deterministic fallback."""
    ops_penalty = min(
        Decimal("0.70"),
        Decimal(snapshot.stock_out_places) * Decimal("0.20")
        + Decimal(snapshot.at_risk_places) * Decimal("0.10")
        + Decimal(snapshot.excess_places) * Decimal("0.05"),
    )
    ops_score = max(Decimal("0.1000"), _ONE - ops_penalty).quantize(Decimal("0.0001"))
    outlook_penalty = (
        Decimal("0.25")
        if (waste_breached or (snapshot.compliance_enabled and snapshot.expired_lots > 0))
        else Decimal("0.00")
    )
    outlook_score = max(Decimal("0.2000"), Decimal("0.8000") - outlook_penalty).quantize(Decimal("0.0001"))
    demand_score = Decimal("0.5500") if bought_ahead else Decimal("0.7500")
    overall_score = ((ops_score + outlook_score + demand_score) / Decimal("3")).quantize(Decimal("0.0001"))

    aspect_list: list[TriageAspectScore] = []
    if snapshot.cost_visible:
        fin_score = (
            Decimal("0.3500")
            if ppv_breached
            else (Decimal("0.5500") if snapshot.excess_places > 0 else Decimal("0.8000"))
        )
        aspect_list.append(
            TriageAspectScore(aspect="financial performance", score=fin_score, label=_label_from_score(fin_score))
        )
    aspect_list.extend(
        [
            TriageAspectScore(
                aspect="operations, supply, and capacity", score=ops_score, label=_label_from_score(ops_score)
            ),
            TriageAspectScore(
                aspect="demand and commercial traction", score=demand_score, label=_label_from_score(demand_score)
            ),
            TriageAspectScore(
                aspect="outlook and expectations", score=outlook_score, label=_label_from_score(outlook_score)
            ),
            TriageAspectScore(
                aspect="overall company sentiment", score=overall_score, label=_label_from_score(overall_score)
            ),
        ]
    )
    return overall_score, tuple(aspect_list)


def deterministic_fallback_triage(
    snapshot: TriageSnapshotInput,
    *,
    degraded_reason: str = "kev_unavailable",
) -> TriageAssessment:
    """Pure Piggies rule-based fallback when Kev-0.8B is unconfigured or offline."""
    waste_breached = any(r.above_target for r in snapshot.waste_rates)
    ppv_breached = snapshot.cost_visible and any(g.flagged for g in snapshot.ppv_groups)
    bought_ahead = any(c.overbuy or (snapshot.cost_visible and c.over_cost) for c in snapshot.comparisons)
    expiry_risk = snapshot.compliance_enabled and (snapshot.expired_lots > 0 or snapshot.expiring_lots > 0)

    bottleneck, disposition, confidence = _fallback_bottleneck_and_disposition(
        snapshot,
        waste_breached=waste_breached,
        ppv_breached=ppv_breached,
        bought_ahead=bought_ahead,
        expiry_risk=expiry_risk,
    )
    overall_score, aspects = _fallback_aspect_scores(
        snapshot,
        waste_breached=waste_breached,
        ppv_breached=ppv_breached,
        bought_ahead=bought_ahead,
    )
    escalate = (
        Decimal("0.7500")
        if (snapshot.stock_out_places > 0 or (snapshot.compliance_enabled and snapshot.expired_lots > 0))
        else (Decimal("0.4500") if bottleneck != "none" else Decimal("0.1000"))
    )

    return TriageAssessment(
        source="deterministic_fallback",
        degraded=True,
        degraded_reason=degraded_reason,
        overall_health=_health_from_signals(escalate_noul=escalate, overall_score=overall_score, bottleneck=bottleneck),
        primary_bottleneck=bottleneck,
        bottleneck_confidence=confidence,
        recommended_disposition=disposition,
        escalate_noul=escalate,
        aspects=aspects,
        deep_links=_deep_links_for_bottleneck(
            bottleneck,
            cost_visible=snapshot.cost_visible,
            compliance_enabled=snapshot.compliance_enabled,
        ),
    )


def map_domain_questions(questions: Mapping[str, DomainQuestionSpec]) -> dict[str, Any]:
    """Helper hook placeholder; application layer converts ``DomainQuestionSpec`` to port types."""
    return dict(questions)
