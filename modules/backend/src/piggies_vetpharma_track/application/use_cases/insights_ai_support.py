"""Shared application helpers for on-demand Insights AI handlers (Phase 1 & Phase 3)."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Mapping
from dataclasses import replace
from uuid import UUID

from piggies_vetpharma_track.application.ports.ai_cache import AiAnalysisCachePort
from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceQuestion,
    NoulQuestion,
    ScoreQuestion,
    SystemOneQuestion,
)
from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccess, InsightsAccessResolver
from piggies_vetpharma_track.application.use_cases.insights_reads import (
    ExpiryHandler,
    ExpiryResult,
    OverviewHandler,
    OverviewResult,
    PurchasingHandler,
    PurchasingResult,
    StockHandler,
    StockResult,
    WasteHandler,
    WasteReport,
)
from piggies_vetpharma_track.application.use_cases.insights_support import InsightsReadCommand, ReadMeta
from piggies_vetpharma_track.domain.insights.triage_verbalizer import (
    DomainChoiceQuestion,
    DomainNoulQuestion,
    DomainQuestionSpec,
    TriageComparisonInput,
    TriageCoverPlaceInput,
    TriageMoneyDeltaInput,
    TriageMoneyInput,
    TriagePpvInput,
    TriageSnapshotInput,
    TriageWasteRateInput,
)


def gather_insights_reads(  # pylint: disable=too-many-arguments,too-many-locals
    *,
    tenant_id: UUID,
    user_id: UUID,
    command: InsightsReadCommand,
    access_resolver: InsightsAccessResolver,
    overview: OverviewHandler,
    stock: StockHandler,
    purchasing: PurchasingHandler,
    waste: WasteHandler,
    expiry: ExpiryHandler,
) -> tuple[
    InsightsAccess,
    OverviewResult,
    StockResult,
    PurchasingResult | None,
    WasteReport,
    ExpiryResult | None,
]:
    """Run scoped Insights handlers while guarding ``PurchasingHandler`` and ``ExpiryHandler``."""
    access = access_resolver.resolve(tenant_id=tenant_id, user_id=user_id)
    normalized = replace(command, group_by="none", bucket=None, statuses=(), expiring_only=False)
    overview_res = overview.handle(tenant_id=tenant_id, user_id=user_id, command=normalized)
    stock_res = stock.handle(tenant_id=tenant_id, user_id=user_id, command=normalized)
    waste_res = waste.handle(tenant_id=tenant_id, user_id=user_id, command=normalized)
    purchasing_res = (
        purchasing.handle(tenant_id=tenant_id, user_id=user_id, command=normalized) if access.can_see_cost else None
    )
    expiry_res = (
        expiry.handle(tenant_id=tenant_id, user_id=user_id, command=normalized) if access.compliance_enabled else None
    )
    return access, overview_res, stock_res, purchasing_res, waste_res, expiry_res


def _sorted_uuid_strs(values: frozenset[UUID] | tuple[UUID, ...] | None) -> list[str] | None:
    if values is None:
        return None
    return sorted(str(v) for v in values)


def build_insights_ai_cache_key(  # pylint: disable=too-many-arguments
    *,
    prefix: str,
    tenant_id: UUID,
    access: InsightsAccess,
    command: InsightsReadCommand,
    meta: ReadMeta,
    overview: OverviewResult,
    stock: StockResult,
    purchasing: PurchasingResult | None,
    waste: WasteReport,
    expiry: ExpiryResult | None,
) -> str:
    """Build deterministic SHA-256 cache key scoped by tenant, permissions, filters, and data watermark."""
    payload = {
        "tenant_id": str(tenant_id),
        "mode": access.mode,
        "scope": {
            "sites": _sorted_uuid_strs(access.scope.site_ids),
            "barns": _sorted_uuid_strs(access.scope.barn_ids),
            "items": _sorted_uuid_strs(access.scope.item_ids),
            "item_classes": sorted(access.scope.item_classes) if access.scope.item_classes is not None else None,
            "suppliers": _sorted_uuid_strs(access.scope.supplier_ids),
        },
        "cost_visible": access.can_see_cost,
        "compliance_enabled": access.compliance_enabled,
        "filters": {
            "sites": sorted(str(v) for v in command.filters.site_ids),
            "barns": sorted(str(v) for v in command.filters.barn_ids),
            "items": sorted(str(v) for v in command.filters.item_ids),
            "item_classes": sorted(command.filters.item_classes),
            "reference_products": sorted(str(v) for v in command.filters.reference_product_ids),
            "suppliers": sorted(str(v) for v in command.filters.supplier_ids),
            "stages": sorted(str(v) for v in command.filters.stage_ids),
            "currency": command.filters.currency,
        },
        "window": [meta.start.isoformat(), meta.end.isoformat()],
        "scenario": [command.scenario.min_days, command.scenario.max_days, command.scenario.basis],
        "watermark": {
            "received_m": overview.received.movements,
            "consumed_m": overview.consumed.movements,
            "waste_m": waste.movements,
            "places": stock.places,
            "stock_out": overview.excess.stock_out_places,
            "at_risk": overview.excess.at_risk_places,
            "excess": overview.excess.places,
            "cover_sig": [
                [str(r.place.site_id), str(r.place.item_id), str(r.on_hand), r.status] for r in stock.rows[:25]
            ],
            "comps": purchasing.comparison_total if purchasing is not None else overview.comparison_total,
            "exp_lots": expiry.lot_count if expiry is not None else 0,
            "expired": expiry.expired.lots if expiry is not None else 0,
        },
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return f"{prefix}:{digest}"


def await_inflight_cache_json(
    cache: AiAnalysisCachePort,
    cache_key: str,
    *,
    attempts: int = 3,
    delay_seconds: float = 0.05,
) -> str | None:
    """Briefly poll ``cache`` when another worker holds the single-flight lock."""
    for _ in range(attempts):
        time.sleep(delay_seconds)
        cached = cache.get_json(cache_key)
        if cached is not None:
            return cached
    return None


def to_port_questions(questions: Mapping[str, DomainQuestionSpec]) -> dict[str, SystemOneQuestion]:
    """Convert pure domain question specs into ``DecisionModelPort`` types."""
    out: dict[str, SystemOneQuestion] = {}
    for key, spec in questions.items():
        if isinstance(spec, DomainChoiceQuestion):
            out[key] = ChoiceQuestion(instructions=spec.instructions, criteria=spec.criteria)
        elif isinstance(spec, DomainNoulQuestion):
            out[key] = NoulQuestion(instructions=spec.instructions)
        else:
            out[key] = ScoreQuestion(instructions=spec.instructions, criteria=spec.criteria)
    return out


def to_triage_snapshot_input(  # pylint: disable=too-many-arguments,too-many-locals
    *,
    overview: OverviewResult,
    stock: StockResult,
    purchasing: PurchasingResult | None,
    waste: WasteReport,
    expiry: ExpiryResult | None,
    cost_visible: bool,
    compliance_enabled: bool,
    include_stock: bool = True,
    include_waste: bool = True,
    include_purchasing: bool = True,
    include_expiry: bool = True,
) -> TriageSnapshotInput:
    """Map handler outputs into pure domain ``TriageSnapshotInput``.

    Optional ``include_*`` flags mask report families disabled in Insights configuration so
    deep analysis only reasons over active report data feeds.
    """
    use_purchasing = include_purchasing and purchasing is not None and cost_visible
    use_expiry = include_expiry and compliance_enabled
    if include_purchasing:
        comparisons_src = purchasing.comparisons if purchasing is not None else overview.comparisons
    else:
        comparisons_src = ()
    return TriageSnapshotInput(
        start=overview.meta.start,
        end=overview.meta.end,
        previous_start=overview.meta.previous_start,
        previous_end=overview.meta.previous_end,
        cost_visible=cost_visible,
        compliance_enabled=use_expiry,
        stock_out_places=overview.excess.stock_out_places if include_stock else 0,
        at_risk_places=overview.excess.at_risk_places if include_stock else 0,
        excess_places=overview.excess.places if include_stock else 0,
        total_places=stock.places if include_stock else 0,
        excess_value=tuple(
            TriageMoneyInput(currency=m.currency, amount=m.amount) for m in (overview.excess.value or ())
        )
        if cost_visible and include_stock
        else (),
        received_money=tuple(
            TriageMoneyDeltaInput(currency=m.currency, amount=m.amount, previous=m.previous, change_pct=m.change_pct)
            for m in (overview.received.money or ())
        )
        if cost_visible
        else (),
        consumed_money=tuple(
            TriageMoneyDeltaInput(currency=m.currency, amount=m.amount, previous=m.previous, change_pct=m.change_pct)
            for m in (overview.consumed.money or ())
        )
        if cost_visible
        else (),
        waste_movements=waste.movements if include_waste else 0,
        waste_money=tuple(
            TriageMoneyDeltaInput(currency=m.currency, amount=m.amount, previous=m.previous, change_pct=m.change_pct)
            for m in (waste.total or ())
        )
        if cost_visible and include_waste
        else (),
        waste_rates=tuple(
            TriageWasteRateInput(
                currency=r.currency,
                rate_pct=r.rate_pct,
                target_pct=r.target_pct,
                above_target=r.above_target,
            )
            for r in (waste.rates or ())
        )
        if include_waste
        else (),
        expired_lots=(
            (
                expiry.expired.lots
                if expiry is not None
                else (overview.expiring.expired_lots if overview.expiring else 0)
            )
            if use_expiry
            else 0
        ),
        expiring_lots=(
            (expiry.lot_count if expiry is not None else (overview.expiring.lots if overview.expiring else 0))
            if use_expiry
            else 0
        ),
        expiring_money=tuple(
            TriageMoneyInput(currency=m.currency, amount=m.amount)
            for m in (overview.expiring.money if overview.expiring and overview.expiring.money else ())
        )
        if cost_visible and use_expiry
        else (),
        ppv_tolerance_pct=(purchasing.ppv_tolerance_pct if purchasing is not None and use_purchasing else None),
        ppv_groups=tuple(
            TriagePpvInput(
                group_name=g.group.name,
                currency=g.currency,
                variance=g.variance,
                variance_pct=g.variance_pct,
                flagged=g.flagged,
            )
            for g in (purchasing.ppv if purchasing is not None and use_purchasing else ())
        ),
        best_prices_count=(len(purchasing.best_prices) if purchasing is not None and use_purchasing else 0),
        cover_rows=tuple(
            TriageCoverPlaceInput(
                site_id=r.place.site_id,
                site_code=r.place.site_code,
                site_name=r.place.site_name,
                barn_id=r.place.barn_id,
                barn_code=r.place.barn_code,
                item_id=r.place.item_id,
                item_code=r.place.item_code,
                item_name=r.place.item_name,
                quantity_uom=r.place.quantity_uom,
                status=r.status,
                on_hand=r.on_hand,
                daily_demand=r.daily_demand,
                cover_days=r.cover_days,
                min_days=r.min_days,
                max_days=r.max_days,
            )
            for r in (stock.rows if include_stock else ())
        ),
        comparisons=tuple(
            TriageComparisonInput(
                po_number=c.po_number,
                site_id=c.site_id,
                site_code=c.site_code,
                item_id=c.item_id,
                item_code=c.item_code,
                supplier_code=c.supplier_code,
                overbuy=c.overbuy,
                over_cost=c.over_cost if cost_visible else False,
                on_hand_qty=c.on_hand_qty,
                received_qty=c.received_qty,
                wasted_qty=c.wasted_qty,
            )
            for c in comparisons_src
        ),
    )
