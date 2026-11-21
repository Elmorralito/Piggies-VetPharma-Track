"""Response schemas for ``/v1/insights``.

Built straight from the handler results (``from_attributes``). Routes serialize with
``exclude_none``: a field that is absent was either not applicable or not permitted
(money without ``insights.cost.view``). ``meta.cost_visible`` says which.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MoneyResponse(_Out):
    """An amount in one currency. Currencies are never added together."""

    currency: str
    amount: Decimal


class MoneyDeltaResponse(_Out):
    """An amount against the previous equal range."""

    currency: str
    amount: Decimal
    previous: Decimal
    change_pct: Decimal | None = None


class SeriesPointResponse(_Out):
    """One time bucket."""

    bucket_start: date
    money: list[MoneyResponse]


class GroupResponse(_Out):
    """One bucket of the requested ``group_by``."""

    key: str
    code: str
    name: str


class ScopeSummaryResponse(_Out):
    """What the caller is looking at. A null count means that dimension is not narrowed."""

    mode: str
    sites: int | None = None
    barns: int | None = None
    items: int | None = None
    item_classes: list[str] | None = None
    suppliers: int | None = None
    empty: bool


class MetaResponse(_Out):
    """Range, grouping, scope, and what was hidden. On every Insights response."""

    as_of: datetime
    start: date
    end: date
    previous_start: date
    previous_end: date
    group_by: str
    bucket: str | None = None
    cost_visible: bool
    scope: ScopeSummaryResponse
    notes: list[str]


class PlaceResponse(_Out):
    """An item at a site and barn."""

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    site_name: str
    barn_id: UUID
    barn_code: str
    barn_name: str
    stage_id: UUID | None = None
    stage_code: str | None = None
    stage_name: str | None = None


class CoverRowResponse(_Out):
    """Stock of one item at one place, against its days-of-cover thresholds.

    ``*_level`` says where each rule came from: ``item``, ``item_class``, ``site``, ``tenant``,
    ``system``, ``stock_policy`` (lead time plus safety stock), or ``scenario`` (this view only).
    """

    place: PlaceResponse
    on_hand: Decimal
    daily_demand: Decimal
    cover_days: Decimal | None = None
    status: str
    excess_quantity: Decimal
    trailing_days: int
    min_days: Decimal
    max_days: Decimal
    min_level: str
    max_level: str
    demand_basis: str
    basis_level: str
    value: list[MoneyResponse] | None = None
    excess_value: list[MoneyResponse] | None = None


# ----------------------------------------------------------------------------- waste


class ReasonTotalResponse(_Out):
    """Waste for one recorded reason."""

    reason_code: str
    movements: int
    quantity: Decimal | None = None
    money: list[MoneyResponse] | None = None


class WasteGroupResponse(_Out):
    """Waste for one group, split by reason."""

    group: GroupResponse
    movements: int
    quantity: Decimal | None = None
    money: list[MoneyResponse] | None = None
    reasons: list[ReasonTotalResponse]


class WasteRateResponse(_Out):
    """Waste as a share of use, against its target and where the target came from."""

    currency: str
    rate_pct: Decimal | None = None
    target_pct: Decimal
    target_level: str
    above_target: bool


class WasteInsightsResponse(_Out):
    """``GET /v1/insights/waste``."""

    meta: MetaResponse
    movements: int
    total: list[MoneyDeltaResponse] | None = None
    rates: list[WasteRateResponse] | None = None
    groups: list[WasteGroupResponse]
    series: list[SeriesPointResponse] | None = None


# ----------------------------------------------------------------------------- stock


class StockGroupResponse(_Out):
    """Inventory for one group."""

    group: GroupResponse
    items: int
    value: list[MoneyResponse] | None = None


class StatusTotalResponse(_Out):
    """How many places sit in one cover status, and what they hold."""

    status: str
    places: int
    value: list[MoneyResponse] | None = None
    excess_value: list[MoneyResponse] | None = None


class FlowRowResponse(_Out):
    """Bought against used over the range for one item at one site."""

    place: PlaceResponse
    received: Decimal
    consumed: Decimal
    ratio: Decimal | None = None


class StockInsightsResponse(_Out):
    """``GET /v1/insights/stock``."""

    meta: MetaResponse
    inventory_value: list[MoneyResponse] | None = None
    groups: list[StockGroupResponse]
    statuses: list[StatusTotalResponse]
    excess_value: list[MoneyResponse] | None = None
    places: int
    rows: list[CoverRowResponse]
    flows: list[FlowRowResponse]


# ----------------------------------------------------------------------------- purchasing


class SpendGroupResponse(_Out):
    """Money for one group."""

    group: GroupResponse
    movements: int
    quantity: Decimal | None = None
    money: list[MoneyResponse]


class SpendBlockResponse(_Out):
    """A total against the previous range, the breakdown, and the series."""

    total: list[MoneyDeltaResponse]
    movements: int
    groups: list[SpendGroupResponse]
    series: list[SeriesPointResponse]


class PpvGroupResponse(_Out):
    """Paid versus ordered for one group."""

    group: GroupResponse
    currency: str
    variance: Decimal
    ordered_amount: Decimal
    received_amount: Decimal
    variance_pct: Decimal | None = None
    flagged: bool
    receipts: int


class PricePointResponse(_Out):
    """Weighted average cost in one bucket."""

    bucket_start: date
    average_cost: Decimal
    quantity: Decimal


class PriceSeriesResponse(_Out):
    """How one supplier's price for one item moved."""

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    supplier: GroupResponse
    currency: str
    change_pct: Decimal | None = None
    points: list[PricePointResponse]


class BestPriceResponse(_Out):
    """The cheapest supplier for an item over the range."""

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    currency: str
    best_supplier: GroupResponse
    best_cost: Decimal
    average_cost: Decimal
    suppliers: int
    potential_saving: Decimal


class PurchaseComparisonResponse(_Out):
    """One purchase-order line against later use of the lots it created."""

    line_id: UUID
    purchase_order_id: UUID
    po_number: str
    line_number: int
    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    supplier_code: str
    supplier_name: str
    ordered_qty: Decimal
    received_qty: Decimal
    consumed_qty: Decimal
    wasted_qty: Decimal
    on_hand_qty: Decimal
    ordered_unit_cost: Decimal | None = None
    received_unit_cost: Decimal | None = None
    currency: str | None = None
    overbuy: bool
    over_cost: bool
    opportunities: list[str]
    opportunity_value: list[MoneyResponse] | None = None
    movements: int = 0
    use_status: str | None = None


class MonthlyQuantityResponse(_Out):
    """A quantity kept in the unit recorded on the purchase line."""

    uom: str
    quantity: Decimal


class MonthlyCellResponse(_Out):
    """What one product bought in one calendar month.

    ``quantity`` is the amount in the product's ``quantity_uom``. ``quantities``
    lists every unit bought that month, so a product bought both by the package
    and by its catalog unit stays one row.
    """

    lines: int
    quantity: Decimal
    money: list[MoneyResponse]
    quantities: list[MonthlyQuantityResponse] = Field(default_factory=list)


class MonthlyProductResponse(_Out):
    """One registered product with a cell for every month of the report."""

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    quantity_uom: str
    cells: list[MonthlyCellResponse]


class MonthlyPurchasingResponse(_Out):
    """``GET /v1/insights/purchasing/monthly``."""

    meta: MetaResponse
    months: list[date]
    products: list[MonthlyProductResponse]


class PurchasingInsightsResponse(_Out):
    """``GET /v1/insights/purchasing``."""

    meta: MetaResponse
    committed: SpendBlockResponse
    received: SpendBlockResponse
    ppv_tolerance_pct: Decimal
    ppv: list[PpvGroupResponse]
    prices: list[PriceSeriesResponse]
    best_prices: list[BestPriceResponse]
    comparisons: list[PurchaseComparisonResponse]
    comparison_total: int


# ----------------------------------------------------------------------------- expiry


class ExpiryBucketResponse(_Out):
    """Lots expiring within ``up_to_days`` (and after the previous boundary)."""

    up_to_days: int
    lots: int
    money: list[MoneyResponse] | None = None


class ExpiredTotalResponse(_Out):
    """Lots past expiry that still hold stock."""

    lots: int
    money: list[MoneyResponse] | None = None


class ExpiringLotResponse(_Out):
    """One lot inside its item's alert window, or already expired."""

    lot_id: UUID
    lot_code: str
    place: PlaceResponse
    expiry_date: date
    days_left: int
    quantity: Decimal
    status: str
    up_to_days: int | None = None
    money: list[MoneyResponse] | None = None


class ExpiryInsightsResponse(_Out):
    """``GET /v1/insights/expiry``."""

    meta: MetaResponse
    buckets: list[ExpiryBucketResponse]
    expired: ExpiredTotalResponse
    no_expiry_lots: int
    lot_count: int
    lots: list[ExpiringLotResponse]


# ----------------------------------------------------------------------------- overview


class SpendKpiResponse(_Out):
    """A spend figure against the previous equal range, with its trend."""

    movements: int
    money: list[MoneyDeltaResponse] | None = None
    series: list[SeriesPointResponse] | None = None


class ExcessKpiResponse(_Out):
    """Stock above the days-of-cover limit, with at-risk and stock-out counts."""

    places: int
    at_risk_places: int
    stock_out_places: int
    value: list[MoneyResponse] | None = None


class WasteKpiResponse(_Out):
    """Waste against the previous range, and the rate against its target."""

    movements: int
    money: list[MoneyDeltaResponse] | None = None
    rates: list[WasteRateResponse] | None = None


class ExpiringKpiResponse(_Out):
    """Lots inside the first expiry boundary, plus expired stock still on hand."""

    first_boundary_days: int
    lots: int
    money: list[MoneyResponse] | None = None
    expired_lots: int


class TurnoverResponse(_Out):
    """Consumed cost divided by average period-end inventory value, for this range."""

    currency: str
    ratio: Decimal
    samples: int
    benchmark_low: Decimal
    benchmark_high: Decimal


class ReportedMovementResponse(_Out):
    """A converted total. Currencies in ``unconverted`` were left out of ``amount``."""

    amount: Decimal | None = None
    unconverted: list[str] = Field(default_factory=list)


class ReportedMoneyResponse(_Out):
    """Read-time totals in the reporting currency. They do not replace the per-currency figures."""

    currency: str
    received: ReportedMovementResponse
    consumed: ReportedMovementResponse
    waste: ReportedMovementResponse


class OverviewInsightsResponse(_Out):
    """``GET /v1/insights/overview``."""

    meta: MetaResponse
    received: SpendKpiResponse
    consumed: SpendKpiResponse
    excess: ExcessKpiResponse
    waste: WasteKpiResponse
    expiring: ExpiringKpiResponse | None = None
    top_overbought: list[CoverRowResponse]
    top_at_risk: list[CoverRowResponse]
    top_waste: list[WasteGroupResponse]
    comparisons: list[PurchaseComparisonResponse]
    comparison_total: int
    turnover: list[TurnoverResponse] | None = None
    reported: ReportedMoneyResponse | None = None


class InsightsAiRequestBody(BaseModel):
    """JSON filter body for on-demand ``POST /v1/insights/ai-triage`` and ``/ai-analysis``."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    site_id: list[UUID] = Field(default_factory=list)
    barn_id: list[UUID] = Field(default_factory=list)
    item_id: list[UUID] = Field(default_factory=list)
    item_class: list[str] = Field(default_factory=list)
    reference_product_id: list[UUID] = Field(default_factory=list)
    supplier_id: list[UUID] = Field(default_factory=list)
    stage_id: list[UUID] = Field(default_factory=list)
    currency: str | None = None
    from_date: date | None = Field(default=None, alias="from")
    to_date: date | None = Field(default=None, alias="to")
    bucket: str | None = None
    limit: int = Field(default=50, ge=1, le=500)
    cover_min_days: int | None = None
    cover_max_days: int | None = None
    cover_basis: str | None = None
    force_refresh: bool = False


class AiTriageAspectScoreResponse(_Out):
    """Calibrated aspect score for Phase 1 triage."""

    aspect: str
    score: Decimal
    label: str


class AiTriageDeepLinkResponse(_Out):
    """Actionable link aligned with ``insightsTriage.ts``."""

    href: str
    label_key: Literal["primary", "secondary", "replenishment", "admin"]


class AiTriageResponse(_Out):
    """``POST /v1/insights/ai-triage``."""

    meta: MetaResponse
    source: str
    degraded: bool
    degraded_reason: str | None = None
    overall_health: Literal["critical", "watch", "healthy"]
    primary_bottleneck: str
    bottleneck_confidence: Decimal
    recommended_disposition: str
    escalate_noul: Decimal
    aspects: list[AiTriageAspectScoreResponse]
    deep_links: list[AiTriageDeepLinkResponse]
    cached: bool
    latency_ms: int


class AspectScoreResponse(_Out):
    """Calibrated 3-class probabilities from FinSentQwen-14B or deterministic fallback."""

    aspect: str
    label: Literal["positive", "negative", "no signal"]
    prob_positive: Decimal
    prob_negative: Decimal
    prob_no_signal: Decimal
    confidence: Decimal


class LocationAnalysisSliceResponse(_Out):
    """Tenant or per-site 5-aspect financial sentiment assessment."""

    site_id: UUID | None = None
    site_code: str | None = None
    site_name: str | None = None
    health_status: Literal["critical", "watch", "healthy"]
    overall_sentiment: AspectScoreResponse
    aspects: list[AspectScoreResponse]
    executive_summary: str


class FinancialInsightItemResponse(_Out):
    """Grounded financial or operational insight."""

    insight_id: str
    category: str
    aspect: str
    sentiment: Literal["positive", "negative", "no signal"]
    confidence: Decimal
    site_id: UUID | None = None
    site_code: str | None = None
    headline: str
    narrative: str
    impact_money: list[MoneyResponse] | None = None
    supporting_metrics: dict[str, str] = Field(default_factory=dict)


class InferredAlertResponse(_Out):
    """Actionable alert corroborated by domain thresholds and ensemble consensus."""

    alert_id: str
    severity: Literal["info", "warning", "critical"]
    category: str
    guidance_key: str
    aspect: str
    aspect_prob_negative: Decimal
    confidence: Decimal
    site_id: UUID | None = None
    site_code: str | None = None
    item_id: UUID | None = None
    item_code: str | None = None
    title: str
    explanation: str
    recommended_action: str
    exposure_money: list[MoneyResponse] | None = None
    deep_links: list[AiTriageDeepLinkResponse] = Field(default_factory=list)


class TenantLocationFinancialAnalysisResponse(_Out):
    """``POST /v1/insights/ai-analysis``."""

    meta: MetaResponse
    source: str
    degraded: bool
    degraded_reason: str | None = None
    consensus_status: Literal["confirmed_critical", "confirmed_warning", "divergent_watch", "healthy"]
    ensemble_risk_score: Decimal
    primary_bottleneck: str
    recommended_disposition: str
    escalate_noul: Decimal
    envelope_sha256: str
    tenant_analysis: LocationAnalysisSliceResponse
    site_analyses: list[LocationAnalysisSliceResponse]
    insights: list[FinancialInsightItemResponse]
    alerts: list[InferredAlertResponse]
    cached: bool
    latency_ms: int


SupersetDashboardKind = Literal[
    "panel",
    "overview",
    "purchasing",
    "monthly",
    "stock",
    "waste",
    "expiry",
    "balance",
]


class SupersetEmbedTokenRequest(BaseModel):
    """Request body for ``POST /v1/insights/embed-token``."""

    dashboard_kind: SupersetDashboardKind = "overview"
    site_id: list[UUID] = Field(default_factory=list)
    barn_id: list[UUID] = Field(default_factory=list)
    item_id: list[UUID] = Field(default_factory=list)
    item_class: list[str] = Field(default_factory=list)
    reference_product_id: list[UUID] = Field(default_factory=list)
    supplier_id: list[UUID] = Field(default_factory=list)
    stage_id: list[UUID] = Field(default_factory=list)
    currency: str | None = None


class SupersetEmbedTokenResponse(_Out):
    """Response for ``POST /v1/insights/embed-token``."""

    enabled: bool
    superset_public_url: str
    dashboard_kind: SupersetDashboardKind
    dashboard_id: str
    guest_token: str | None = None
    expires_in_seconds: int
    cost_visible: bool
    rls_clauses: list[str]
