"""Management reads: overview, stock, waste, purchasing, and expiry.

Every figure is derived from the ledger and purchase orders at request time. Scope
is resolved from live grants and stored rules on every call. Money is grouped per
currency, never summed across currencies, and omitted (not zeroed) when the caller
cannot see it.
"""

# pylint: disable=too-many-locals,too-many-instance-attributes,too-many-lines

from __future__ import annotations

import heapq
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

from piggies_vetpharma_track.application.ports.insights import (
    ALL_GROUP,
    CatalogItemRow,
    Group,
    InsightsQuery,
    LedgerTotal,
    LotRow,
    MoneyRow,
    MonthlyPurchaseRow,
    Place,
    PriceRow,
    PurchaseLineFact,
    SpendResult,
    StockRow,
    VarianceRow,
    WasteRow,
)
from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccessResolver
from piggies_vetpharma_track.application.use_cases.insights_support import (
    NOTE_COMPARISON_PO_LINE,
    NOTE_CONSUMPTION_FOLLOWS_RECEIPTS,
    NOTE_ORDERS_SITE_GRAIN,
    NOTE_ORDERS_STAGE,
    NOTE_UNCOSTED,
    CoverRow,
    InsightsReadCommand,
    Money,
    MoneyDelta,
    ReadContext,
    ReadMeta,
    SeriesPoint,
    analyse_cover,
    build_context,
    count_uncosted,
    mask_cover,
    money_deltas,
    series_points,
    shown,
    sum_money,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT
from piggies_vetpharma_track.domain.insights import (
    DateRange,
    InsightsCostForbiddenError,
    InsightsFeatureDisabledError,
)
from piggies_vetpharma_track.domain.insights.fx import FxRateQuote, convert_total
from piggies_vetpharma_track.domain.insights.kpi import (
    COVER_AT_RISK,
    COVER_EXCESS,
    COVER_STATUSES,
    COVER_STOCK_OUT,
    percent_change,
    purchased_vs_consumed,
    waste_rate,
)
from piggies_vetpharma_track.domain.insights.turnover import TurnoverRatio as TurnoverFigure
from piggies_vetpharma_track.domain.insights.turnover import sample_dates, turnover_ratios
from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
    MOVEMENT_TYPE_WASTE,
)

_ZERO = Decimal(0)
_HUNDRED = Decimal(100)
_MAX_LIMIT = 500

STOCK_GROUPS: tuple[str, ...] = ("none", "site", "barn", "stage", "item", "item_class")
WASTE_GROUPS: tuple[str, ...] = ("none", "site", "barn", "stage", "item", "item_class", "supplier")
PURCHASING_GROUPS: tuple[str, ...] = ("none", "site", "item", "item_class", "supplier")
OVERVIEW_GROUPS: tuple[str, ...] = ("none",)
EXPIRY_GROUPS: tuple[str, ...] = ("none",)


def _limit(command: InsightsReadCommand) -> int:
    return max(1, min(command.limit, _MAX_LIMIT))


def _over[R](read: Callable[..., R], ctx: ReadContext, tenant_id: UUID, window: DateRange, **extra: Any) -> R:
    """Call one ``InsightsQuery`` read for ``window`` over the caller's scope."""
    return read(tenant_id=tenant_id, scope=ctx.scope, start=window.start, end=window.end, **extra)


def _days(value: object) -> tuple[int, ...]:
    """A day-count list setting (already validated by the catalog) as ints."""
    if not isinstance(value, Sequence):
        raise TypeError("expected a list of day counts")
    return tuple(int(day) for day in value)


class _Reads:
    """Shared wiring: resolve access once, then build a validated context."""

    def __init__(self, *, access: InsightsAccessResolver, query: InsightsQuery) -> None:
        self._access = access
        self._query = query

    def _context(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: InsightsReadCommand,
        allowed_groups: tuple[str, ...],
    ) -> ReadContext:
        access = self._access.resolve(tenant_id=tenant_id, user_id=user_id)
        return build_context(tenant_id=tenant_id, access=access, command=command, allowed_groups=allowed_groups)


# ---------------------------------------------------------------------- waste (shared)


@dataclass(frozen=True, slots=True)
class ReasonTotal:
    """Waste for one recorded reason."""

    reason_code: str
    movements: int
    quantity: Decimal | None
    money: tuple[Money, ...] | None


@dataclass(frozen=True, slots=True)
class WasteGroup:
    """Waste for one group, split by reason."""

    group: Group
    movements: int
    quantity: Decimal | None
    money: tuple[Money, ...] | None
    reasons: tuple[ReasonTotal, ...]


@dataclass(frozen=True, slots=True)
class WasteRate:
    """Waste as a share of use for one currency, against the target and where the target came from."""

    currency: str
    rate_pct: Decimal | None
    target_pct: Decimal
    target_level: str
    above_target: bool


def _waste_groups(rows: tuple[WasteRow, ...], *, visible: bool) -> tuple[WasteGroup, ...]:
    by_group: dict[str, list[WasteRow]] = defaultdict(list)
    labels: dict[str, Group] = {}
    for row in rows:
        by_group[row.group.key].append(row)
        labels[row.group.key] = row.group
    groups: list[WasteGroup] = []
    for key, members in by_group.items():
        by_reason: dict[str, list[WasteRow]] = defaultdict(list)
        for row in members:
            by_reason[row.reason_code or "unspecified"].append(row)
        reasons = tuple(
            ReasonTotal(
                reason_code=reason,
                movements=sum(row.movements for row in found),
                quantity=_quantity(found),
                money=shown(sum_money((row.currency, row.amount) for row in found), visible=visible),
            )
            for reason, found in sorted(by_reason.items())
        )
        groups.append(
            WasteGroup(
                group=labels[key],
                movements=sum(row.movements for row in members),
                quantity=_quantity(members),
                money=shown(sum_money((row.currency, row.amount) for row in members), visible=visible),
                reasons=reasons,
            )
        )
    return tuple(sorted(groups, key=lambda group: (-group.movements, group.group.name)))


def _quantity(rows: list[WasteRow]) -> Decimal | None:
    if any(row.quantity is None for row in rows):
        return None
    return sum((row.quantity for row in rows if row.quantity is not None), _ZERO)


def _waste_rates(
    ctx: ReadContext,
    waste: tuple[Money, ...],
    consumed: tuple[Money, ...],
) -> tuple[WasteRate, ...]:
    target = ctx.access.settings.resolve("waste_rate_target_pct")
    minimum = Decimal(str(ctx.access.settings.value("waste_rate_min_cost")))
    used = {money.currency: money.amount for money in consumed}
    rates: list[WasteRate] = []
    for money in waste:
        rate = waste_rate(money.amount, used.get(money.currency, _ZERO), min_cost=minimum)
        rates.append(
            WasteRate(
                currency=money.currency,
                rate_pct=rate,
                target_pct=Decimal(str(target.value)),
                target_level=target.level,
                above_target=rate is not None and rate > Decimal(str(target.value)),
            )
        )
    return tuple(rates)


@dataclass(frozen=True, slots=True)
class WasteReport:
    """Waste by group and reason, with the rate against its target."""

    meta: ReadMeta
    movements: int
    total: tuple[MoneyDelta, ...] | None
    rates: tuple[WasteRate, ...] | None
    groups: tuple[WasteGroup, ...]
    series: tuple[SeriesPoint, ...] | None


class WasteHandler(_Reads):
    """``GET /v1/insights/waste``."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: InsightsReadCommand) -> WasteReport:
        """Waste cost and rate by reason, product, site, barn, class, or supplier."""
        ctx = self._context(tenant_id=tenant_id, user_id=user_id, command=command, allowed_groups=WASTE_GROUPS)
        visible = ctx.access.can_see_cost
        query = self._query
        current = _over(query.waste_cost, ctx, tenant_id, ctx.range, group_by=ctx.group_by, bucket=ctx.bucket)
        previous = _over(query.waste_cost, ctx, tenant_id, ctx.previous, group_by="none")
        consumed = _over(
            query.received_spend if not ctx.access.consume_module_enabled else query.consumed_cost,
            ctx,
            tenant_id,
            ctx.range,
            group_by="none",
        )
        waste_money = sum_money((row.currency, row.amount) for row in current.rows)
        notes: tuple[str, ...] = (
            (NOTE_UNCOSTED,) if count_uncosted((row.currency, row.movements) for row in current.rows) else ()
        )
        if not ctx.access.consume_module_enabled:
            notes = (*notes, NOTE_CONSUMPTION_FOLLOWS_RECEIPTS)
        groups = _waste_groups(current.rows, visible=visible)
        return WasteReport(
            meta=ctx.meta(*notes),
            movements=sum(row.movements for row in current.rows),
            total=(
                money_deltas(waste_money, sum_money((row.currency, row.amount) for row in previous.rows))
                if visible
                else None
            ),
            rates=(
                _waste_rates(ctx, waste_money, sum_money((row.currency, row.amount) for row in consumed.rows))
                if visible
                else None
            ),
            groups=groups[: _limit(command)],
            series=series_points(current.series) if visible and ctx.bucket else None,
        )


# ---------------------------------------------------------------------- stock


@dataclass(frozen=True, slots=True)
class StockGroup:
    """Inventory for one group."""

    group: Group
    items: int
    value: tuple[Money, ...] | None


@dataclass(frozen=True, slots=True)
class StatusTotal:
    """How many places fall in one cover status, and what they hold."""

    status: str
    places: int
    value: tuple[Money, ...] | None
    excess_value: tuple[Money, ...] | None


@dataclass(frozen=True, slots=True)
class FlowRow:
    """Bought against used over the range for one item at one site."""

    place: Place
    received: Decimal
    consumed: Decimal
    ratio: Decimal | None


@dataclass(frozen=True, slots=True)
class StockResult:
    """Inventory value, days of cover, and purchased-versus-consumed."""

    meta: ReadMeta
    inventory_value: tuple[Money, ...] | None
    groups: tuple[StockGroup, ...]
    statuses: tuple[StatusTotal, ...]
    excess_value: tuple[Money, ...] | None
    places: int
    rows: tuple[CoverRow, ...]
    flows: tuple[FlowRow, ...]


def _stock_label(group_by: str, place: Place) -> Group:  # pylint: disable=too-many-return-statements
    if group_by == "site":
        return Group(str(place.site_id), place.site_code, place.site_name)
    if group_by == "barn":
        return Group(str(place.barn_id), place.barn_code, place.barn_name)
    if group_by == "item":
        return Group(str(place.item_id), place.item_code, place.item_name)
    if group_by == "item_class":
        return Group(place.item_class, place.item_class, place.item_class)
    if group_by == "stage":
        if place.stage_id is None:
            return Group("none", "none", "No stage")
        return Group(str(place.stage_id), place.stage_code or "", place.stage_name or "")
    return ALL_GROUP


def _stock_groups(rows: tuple[StockRow, ...], group_by: str, *, visible: bool) -> tuple[StockGroup, ...]:
    found: dict[str, list[StockRow]] = defaultdict(list)
    labels: dict[str, Group] = {}
    for row in rows:
        label = _stock_label(group_by, row.place)
        found[label.key].append(row)
        labels[label.key] = label
    groups = [
        StockGroup(
            group=labels[key],
            items=len({row.place.item_id for row in members}),
            value=shown(sum_money((row.currency, row.value) for row in members), visible=visible),
        )
        for key, members in found.items()
    ]
    return tuple(sorted(groups, key=lambda group: group.group.name))


def _status_totals(rows: tuple[CoverRow, ...], *, visible: bool) -> tuple[StatusTotal, ...]:
    totals: list[StatusTotal] = []
    for status in COVER_STATUSES:
        members = [row for row in rows if row.status == status]
        if not members:
            continue
        totals.append(
            StatusTotal(
                status=status,
                places=len(members),
                value=shown(
                    sum_money((money.currency, money.amount) for row in members for money in row.value or ()),
                    visible=visible,
                ),
                excess_value=shown(
                    sum_money((money.currency, money.amount) for row in members for money in row.excess_value or ()),
                    visible=visible,
                ),
            )
        )
    return tuple(totals)


def _flows(query: InsightsQuery, ctx: ReadContext) -> tuple[FlowRow, ...]:
    """Supplier receipts against consumption per item and site. Quantities only, so no cost is needed.

    When consume is off, nothing will be posted as used, so each receipt quantity is the consumed quantity.
    """
    received: dict[tuple[UUID, UUID], Decimal] = defaultdict(Decimal)
    consumed: dict[tuple[UUID, UUID], Decimal] = defaultdict(Decimal)
    places: dict[tuple[UUID, UUID], Place] = {}
    movements = (
        (MOVEMENT_TYPE_RECEIPT,)
        if not ctx.access.consume_module_enabled
        else (
            MOVEMENT_TYPE_RECEIPT,
            MOVEMENT_TYPE_CONSUMPTION,
        )
    )
    for movement in movements:
        into = received if movement == MOVEMENT_TYPE_RECEIPT else consumed
        for row in _over(query.movement_quantities, ctx, ctx.tenant_id, ctx.range, movement_type=movement):
            key = (row.place.item_id, row.place.site_id)
            into[key] += row.quantity
            places.setdefault(key, row.place)
    if not ctx.access.consume_module_enabled:
        consumed = dict(received)
    flows = [
        FlowRow(
            place=place,
            received=received.get(key, _ZERO),
            consumed=consumed.get(key, _ZERO),
            ratio=purchased_vs_consumed(received.get(key, _ZERO), consumed.get(key, _ZERO)),
        )
        for key, place in places.items()
    ]
    return tuple(sorted(flows, key=lambda flow: (flow.ratio is None, -(flow.ratio or _ZERO), flow.place.item_code)))


class StockHandler(_Reads):
    """``GET /v1/insights/stock``."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: InsightsReadCommand) -> StockResult:
        """Inventory value, days of cover (at risk, excess, stock-out), and purchased versus consumed."""
        ctx = self._context(tenant_id=tenant_id, user_id=user_id, command=command, allowed_groups=STOCK_GROUPS)
        visible = ctx.access.can_see_cost
        positions = self._query.stock_on_hand(tenant_id=tenant_id, scope=ctx.scope, as_of=ctx.as_of)
        cover = analyse_cover(self._query, ctx, positions, by_barn=ctx.group_by == "barn")
        wanted = {status for status in command.statuses if status in COVER_STATUSES}
        listed = tuple(row for row in cover if not wanted or row.status in wanted)
        excess = sum_money(
            (money.currency, money.amount)
            for row in cover
            if row.status == COVER_EXCESS
            for money in row.excess_value or ()
        )
        return StockResult(
            meta=ctx.meta(*(() if ctx.access.consume_module_enabled else (NOTE_CONSUMPTION_FOLLOWS_RECEIPTS,))),
            inventory_value=shown(sum_money((row.currency, row.value) for row in positions), visible=visible),
            groups=_stock_groups(positions, ctx.group_by, visible=visible),
            statuses=_status_totals(cover, visible=visible),
            excess_value=shown(excess, visible=visible),
            places=len(listed),
            rows=tuple(mask_cover(row, visible=visible) for row in listed[: _limit(command)]),
            flows=_flows(self._query, ctx)[: _limit(command)],
        )


# ---------------------------------------------------------------------- purchasing


@dataclass(frozen=True, slots=True)
class SpendGroup:
    """Money for one group."""

    group: Group
    movements: int
    quantity: Decimal | None
    money: tuple[Money, ...]


@dataclass(frozen=True, slots=True)
class SpendBlock:
    """Total against the previous range, the breakdown, and the series."""

    total: tuple[MoneyDelta, ...]
    movements: int
    groups: tuple[SpendGroup, ...]
    series: tuple[SeriesPoint, ...]


@dataclass(frozen=True, slots=True)
class PpvGroup:  # pylint: disable=too-many-instance-attributes
    """Paid versus ordered for one group."""

    group: Group
    currency: str
    variance: Decimal
    ordered_amount: Decimal
    received_amount: Decimal
    variance_pct: Decimal | None
    flagged: bool
    receipts: int


@dataclass(frozen=True, slots=True)
class PricePoint:
    """Weighted average cost in one bucket."""

    bucket_start: date
    average_cost: Decimal
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class PriceSeries:
    """How one supplier's price for one item moved."""

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    supplier: Group
    currency: str
    change_pct: Decimal | None
    points: tuple[PricePoint, ...]


@dataclass(frozen=True, slots=True)
class BestPrice:  # pylint: disable=too-many-instance-attributes
    """The cheapest supplier for an item over the range, against what was paid on average."""

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    currency: str
    best_supplier: Group
    best_cost: Decimal
    average_cost: Decimal
    suppliers: int
    potential_saving: Decimal


_OVERBUY_SHARE = Decimal("0.5")
_OPPORTUNITY_BUY_LESS = "buy_less"
_OPPORTUNITY_RENEGOTIATE = "renegotiate"
_OPPORTUNITY_USE_BEFORE_EXPIRY = "use_before_expiry"
_OPPORTUNITY_REDUCE_WASTE = "reduce_waste"


@dataclass(frozen=True, slots=True)
class PurchaseComparison:  # pylint: disable=too-many-instance-attributes
    """One purchase-order line against the consumption, waste, and stock of its lots."""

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
    supplier_id: UUID
    supplier_code: str
    supplier_name: str
    ordered_qty: Decimal
    received_qty: Decimal
    consumed_qty: Decimal
    wasted_qty: Decimal
    on_hand_qty: Decimal
    ordered_unit_cost: Decimal | None
    received_unit_cost: Decimal | None
    currency: str | None
    overbuy: bool
    over_cost: bool
    opportunities: tuple[str, ...]
    opportunity_value: tuple[Money, ...] | None
    movements: int = 0
    use_status: str | None = None


def _use_status(fact: PurchaseLineFact) -> str:
    """Whether the lots this line created were ever consumed: pending, none, partial, or consumed."""
    if fact.received_to_date_qty <= 0:
        return "pending"
    if fact.consumed_to_date_qty <= 0:
        return "none"
    return "consumed" if fact.consumed_to_date_qty >= fact.received_to_date_qty else "partial"


def _unit_cost(fact: PurchaseLineFact) -> Decimal:
    return fact.received_unit_cost if fact.received_unit_cost is not None else fact.ordered_unit_cost


def _purchase_comparisons(
    facts: tuple[PurchaseLineFact, ...],
    *,
    visible: bool,
    consume_recorded: bool,
    limit: int,
) -> tuple[tuple[PurchaseComparison, ...], int]:
    """Flag leftover purchases and prices above the order, then sort flags first."""
    rows: list[PurchaseComparison] = []
    for fact in facts:
        consumed = fact.received_qty if not consume_recorded else fact.consumed_qty
        unit = _unit_cost(fact)
        over_cost = (
            fact.received_unit_cost is not None
            and fact.received_qty > 0
            and fact.received_unit_cost > fact.ordered_unit_cost
        )
        overbuy = consume_recorded and fact.received_qty > 0 and fact.on_hand_qty > fact.received_qty * _OVERBUY_SHARE
        opportunities: list[str] = []
        stake = _ZERO
        if overbuy:
            opportunities.append(_OPPORTUNITY_BUY_LESS)
            stake += fact.on_hand_qty * unit
        if over_cost and fact.received_unit_cost is not None:
            opportunities.append(_OPPORTUNITY_RENEGOTIATE)
            stake += (fact.received_unit_cost - fact.ordered_unit_cost) * fact.received_qty
        if fact.expiring_qty > 0:
            opportunities.append(_OPPORTUNITY_USE_BEFORE_EXPIRY)
            stake += fact.expiring_qty * unit
        if fact.wasted_qty > 0:
            opportunities.append(_OPPORTUNITY_REDUCE_WASTE)
            stake += fact.wasted_qty * unit
        money = shown(sum_money(((fact.currency, stake),)), visible=visible) if stake > 0 else None
        rows.append(
            PurchaseComparison(
                line_id=fact.line_id,
                purchase_order_id=fact.purchase_order_id,
                po_number=fact.po_number,
                line_number=fact.line_number,
                item_id=fact.item_id,
                item_code=fact.item_code,
                item_name=fact.item_name,
                quantity_uom=fact.quantity_uom,
                site_id=fact.site_id,
                site_code=fact.site_code,
                supplier_id=fact.supplier_id,
                supplier_code=fact.supplier_code,
                supplier_name=fact.supplier_name,
                ordered_qty=fact.ordered_qty,
                received_qty=fact.received_qty,
                consumed_qty=consumed,
                wasted_qty=fact.wasted_qty,
                on_hand_qty=fact.on_hand_qty,
                ordered_unit_cost=fact.ordered_unit_cost if visible else None,
                received_unit_cost=fact.received_unit_cost if visible else None,
                currency=fact.currency if visible else None,
                overbuy=overbuy,
                over_cost=over_cost,
                opportunities=tuple(opportunities),
                opportunity_value=money,
                movements=fact.receipt_movements
                + (fact.consumption_movements if consume_recorded else 0)
                + fact.waste_movements,
                use_status=_use_status(fact) if consume_recorded else None,
            )
        )
    rows.sort(
        key=lambda row: (
            not (row.overbuy or row.over_cost),
            -max((money.amount for money in row.opportunity_value or ()), default=_ZERO),
            row.po_number,
            row.line_number,
        )
    )
    return tuple(rows[:limit]), len(rows)


@dataclass(frozen=True, slots=True)
class PurchasingResult:  # pylint: disable=too-many-instance-attributes
    """Committed and received spend, price variance, and purchase-versus-use lines."""

    meta: ReadMeta
    committed: SpendBlock
    received: SpendBlock
    ppv_tolerance_pct: Decimal
    ppv: tuple[PpvGroup, ...]
    prices: tuple[PriceSeries, ...]
    best_prices: tuple[BestPrice, ...]
    comparisons: tuple[PurchaseComparison, ...]
    comparison_total: int


def _spend_quantity(rows: list[MoneyRow]) -> Decimal | None:
    """Quantities only add up within one item, so they are shown only when every row has one."""
    if any(row.quantity is None for row in rows):
        return None
    return sum((row.quantity for row in rows if row.quantity is not None), _ZERO)


def _block(current: SpendResult, previous: SpendResult, *, limit: int) -> SpendBlock:
    by_group: dict[str, list[MoneyRow]] = defaultdict(list)
    labels: dict[str, Group] = {}
    for row in current.rows:
        by_group[row.group.key].append(row)
        labels[row.group.key] = row.group
    groups = [
        SpendGroup(
            group=labels[key],
            movements=sum(row.movements for row in members),
            quantity=_spend_quantity(members),
            money=sum_money((row.currency, row.amount) for row in members),
        )
        for key, members in by_group.items()
    ]
    groups.sort(key=lambda group: (-max((money.amount for money in group.money), default=_ZERO), group.group.name))
    return SpendBlock(
        total=money_deltas(
            sum_money((row.currency, row.amount) for row in current.rows),
            sum_money((row.currency, row.amount) for row in previous.rows),
        ),
        movements=sum(row.movements for row in current.rows),
        groups=tuple(groups[:limit]),
        series=series_points(current.series),
    )


def _ppv_groups(rows: tuple[VarianceRow, ...], tolerance: Decimal, *, limit: int) -> tuple[PpvGroup, ...]:
    groups: list[PpvGroup] = []
    for row in rows:
        ordered = row.received_amount - row.variance
        pct = None if ordered == 0 else row.variance / ordered * _HUNDRED
        groups.append(
            PpvGroup(
                group=row.group,
                currency=row.currency,
                variance=row.variance,
                ordered_amount=ordered,
                received_amount=row.received_amount,
                variance_pct=pct,
                flagged=pct is not None and pct > tolerance,
                receipts=row.receipts,
            )
        )
    groups.sort(key=lambda group: (-group.variance, group.group.name))
    return tuple(groups[:limit])


def _price_views(rows: tuple[PriceRow, ...], *, limit: int) -> tuple[tuple[PriceSeries, ...], tuple[BestPrice, ...]]:
    """Per-supplier price series and the cheapest supplier per item×UoM, for the items with the most spend."""
    spend: dict[tuple[UUID, str, str], Decimal] = defaultdict(Decimal)
    for row in rows:
        spend[(row.item_id, row.currency, row.quantity_uom)] += row.average_cost * row.quantity
    top = {key for key, _ in sorted(spend.items(), key=lambda entry: -entry[1])[:limit]}

    series: dict[tuple[UUID, str, str, str], list[PriceRow]] = defaultdict(list)
    totals: dict[tuple[UUID, str, str, str], tuple[Decimal, Decimal]] = defaultdict(lambda: (_ZERO, _ZERO))
    heads: dict[tuple[UUID, str, str], PriceRow] = {}
    for row in rows:
        item_key = (row.item_id, row.currency, row.quantity_uom)
        if item_key not in top:
            continue
        series_key = (row.item_id, row.supplier.key, row.currency, row.quantity_uom)
        series[series_key].append(row)
        paid, quantity = totals[series_key]
        totals[series_key] = (paid + row.average_cost * row.quantity, quantity + row.quantity)
        heads.setdefault(item_key, row)

    views = tuple(
        PriceSeries(
            item_id=points[0].item_id,
            item_code=points[0].item_code,
            item_name=points[0].item_name,
            quantity_uom=points[0].quantity_uom,
            supplier=points[0].supplier,
            currency=points[0].currency,
            change_pct=percent_change(points[-1].average_cost, points[0].average_cost) if len(points) > 1 else None,
            points=tuple(
                PricePoint(bucket_start=p.bucket_start, average_cost=p.average_cost, quantity=p.quantity)
                for p in points
            ),
        )
        for _, points in sorted(
            series.items(),
            key=lambda entry: (entry[1][0].item_code, entry[1][0].quantity_uom, entry[1][0].supplier.code),
        )
    )

    bests: list[BestPrice] = []
    for (item_id, currency, quantity_uom), head in heads.items():
        offers = {
            supplier_key: (paid / quantity, quantity)
            for (found_item, supplier_key, found_currency, found_uom), (paid, quantity) in totals.items()
            if found_item == item_id and found_currency == currency and found_uom == quantity_uom and quantity > 0
        }
        if not offers:
            continue
        cheapest = min(offers.items(), key=lambda offer: offer[1][0])[0]
        total_quantity = sum((quantity for _, quantity in offers.values()), _ZERO)
        average = sum((cost * quantity for cost, quantity in offers.values()), _ZERO) / total_quantity
        best_cost = offers[cheapest][0]
        label = next(row.supplier for row in series[(item_id, cheapest, currency, quantity_uom)])
        bests.append(
            BestPrice(
                item_id=item_id,
                item_code=head.item_code,
                item_name=head.item_name,
                quantity_uom=head.quantity_uom,
                currency=currency,
                best_supplier=label,
                best_cost=best_cost,
                average_cost=average,
                suppliers=len(offers),
                potential_saving=(average - best_cost) * total_quantity if len(offers) > 1 else _ZERO,
            )
        )
    bests.sort(key=lambda best: (-best.potential_saving, best.item_code, best.quantity_uom))
    return views, tuple(bests)


class PurchasingHandler(_Reads):
    """``GET /v1/insights/purchasing``. Cost-only: the caller must be able to see money."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: InsightsReadCommand) -> PurchasingResult:
        """Committed and received spend, price variance, price trend, and the best supplier price."""
        ctx = self._context(tenant_id=tenant_id, user_id=user_id, command=command, allowed_groups=PURCHASING_GROUPS)
        if not ctx.access.can_see_cost:
            raise InsightsCostForbiddenError(
                message="Purchasing insights show money, which this role cannot see",
                details={"permission": "insights.cost.view"},
            )
        limit = _limit(command)
        now, before = ctx.range, ctx.previous
        query = self._query
        committed = _over(query.committed_spend, ctx, tenant_id, now, group_by=ctx.group_by, bucket=ctx.bucket)
        committed_before = _over(query.committed_spend, ctx, tenant_id, before, group_by="none")
        received = _over(query.received_spend, ctx, tenant_id, now, group_by=ctx.group_by, bucket=ctx.bucket)
        received_before = _over(query.received_spend, ctx, tenant_id, before, group_by="none")
        tolerance = Decimal(str(ctx.access.settings.value("ppv_tolerance_pct")))
        prices, bests = _price_views(
            _over(query.price_trend, ctx, tenant_id, now, bucket=ctx.bucket or "month"), limit=limit
        )
        notes = [NOTE_COMPARISON_PO_LINE]
        if not ctx.access.consume_module_enabled:
            notes.append(NOTE_CONSUMPTION_FOLLOWS_RECEIPTS)
        if ctx.scope.barn_ids is not None:
            notes.append(NOTE_ORDERS_SITE_GRAIN)
        if ctx.scope.stage_ids is not None:
            notes.append(NOTE_ORDERS_STAGE)
        comparisons, comparison_total = _purchase_comparisons(
            query.purchase_line_facts(
                tenant_id=tenant_id, scope=ctx.scope, start=now.start, end=now.end, as_of=ctx.as_of
            ),
            visible=True,
            consume_recorded=ctx.access.consume_module_enabled,
            limit=limit,
        )
        return PurchasingResult(
            meta=ctx.meta(*notes),
            committed=_block(committed, committed_before, limit=limit),
            received=_block(received, received_before, limit=limit),
            ppv_tolerance_pct=tolerance,
            ppv=_ppv_groups(
                _over(query.price_variance, ctx, tenant_id, now, group_by=ctx.group_by), tolerance, limit=limit
            ),
            prices=prices,
            best_prices=bests,
            comparisons=comparisons,
            comparison_total=comparison_total,
        )


# ---------------------------------------------------------------------- purchasing by month


@dataclass(frozen=True, slots=True)
class MonthlyQuantity:
    """A quantity kept in the unit recorded on the purchase line."""

    uom: str
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class MonthlyCell:
    """What one product bought in one calendar month."""

    lines: int
    quantity: Decimal
    money: tuple[Money, ...]
    quantities: tuple[MonthlyQuantity, ...] = ()


@dataclass(frozen=True, slots=True)
class MonthlyProduct:
    """One registered product with a cell for every month of the report."""

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    quantity_uom: str
    cells: tuple[MonthlyCell, ...]


@dataclass(frozen=True, slots=True)
class MonthlyPurchasingResult:
    """Purchases per product and calendar month, so a month can be read against the one before."""

    meta: ReadMeta
    months: tuple[date, ...]
    products: tuple[MonthlyProduct, ...]


_MONTHLY_PRODUCT_CAP = 2000


def _month_starts(start: date, end: date) -> tuple[date, ...]:
    months: list[date] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(date(year, month, 1))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return tuple(months)


def _uom_key(value: str) -> str:
    return value.strip().casefold()


def _monthly_products(
    rows: tuple[MonthlyPurchaseRow, ...],
    catalog: tuple[CatalogItemRow, ...],
    months: tuple[date, ...],
) -> tuple[MonthlyProduct, ...]:
    """One row per product. Lines and money combine; each recorded unit keeps its own quantity."""
    position = {month: index for index, month in enumerate(months)}
    catalog_by_id = {item.item_id: item for item in catalog}
    bought: dict[UUID, list[MonthlyPurchaseRow]] = defaultdict(list)
    for row in rows:
        if row.month_start in position:
            bought[row.item_id].append(row)
    products: list[MonthlyProduct] = []
    for item_id, members in bought.items():
        spellings: dict[str, str] = {}
        for row in members:
            spellings.setdefault(_uom_key(row.quantity_uom), row.quantity_uom.strip())
        registered = catalog_by_id.get(item_id)
        if registered is not None and _uom_key(registered.base_uom) in spellings:
            spellings[_uom_key(registered.base_uom)] = registered.base_uom
        if len(spellings) == 1:
            display_uom = next(iter(spellings.values()))
        elif registered is not None:
            display_uom = registered.base_uom
        else:
            display_uom = next(iter(spellings.values()))
        cells: list[MonthlyCell] = []
        for month in months:
            in_month = [row for row in members if row.month_start == month]
            by_uom: dict[str, Decimal] = defaultdict(Decimal)
            for row in in_month:
                by_uom[_uom_key(row.quantity_uom)] += row.quantity
            quantities = tuple(
                MonthlyQuantity(uom=spellings[key], quantity=by_uom[key]) for key in sorted(by_uom) if by_uom[key] != 0
            )
            cells.append(
                MonthlyCell(
                    lines=sum(row.lines for row in in_month),
                    quantity=by_uom.get(_uom_key(display_uom), _ZERO),
                    money=sum_money((row.currency, row.amount) for row in in_month),
                    quantities=quantities,
                )
            )
        head = members[0]
        products.append(
            MonthlyProduct(
                item_id=item_id,
                item_code=head.item_code,
                item_name=head.item_name,
                item_class=head.item_class,
                quantity_uom=display_uom,
                cells=tuple(cells),
            )
        )
    empty = tuple(MonthlyCell(lines=0, quantity=_ZERO, money=()) for _ in months)
    for item in catalog:
        if item.item_id not in bought:
            products.append(
                MonthlyProduct(
                    item_id=item.item_id,
                    item_code=item.item_code,
                    item_name=item.item_name,
                    item_class=item.item_class,
                    quantity_uom=item.base_uom,
                    cells=empty,
                )
            )

    def spent(product: MonthlyProduct) -> Decimal:
        return max(
            (money.amount for cell in product.cells for money in cell.money),
            default=_ZERO,
        )

    products.sort(key=lambda product: (-spent(product), product.item_code))
    return tuple(products[:_MONTHLY_PRODUCT_CAP])


class PurchasingMonthlyHandler(_Reads):
    """``GET /v1/insights/purchasing/monthly``. Cost-only, like the rest of purchasing."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: InsightsReadCommand) -> MonthlyPurchasingResult:
        """Lines, quantity, and money per registered product for each calendar month in the range."""
        ctx = self._context(tenant_id=tenant_id, user_id=user_id, command=command, allowed_groups=PURCHASING_GROUPS)
        if not ctx.access.can_see_cost:
            raise InsightsCostForbiddenError(
                message="Purchasing insights show money, which this role cannot see",
                details={"permission": "insights.cost.view"},
            )
        months = _month_starts(ctx.range.start, ctx.range.end)
        rows = self._query.monthly_purchases(
            tenant_id=tenant_id, scope=ctx.scope, start=ctx.range.start, end=ctx.range.end
        )
        catalog = self._query.catalog_items(tenant_id=tenant_id, scope=ctx.scope)
        notes: list[str] = []
        if ctx.scope.barn_ids is not None:
            notes.append(NOTE_ORDERS_SITE_GRAIN)
        if ctx.scope.stage_ids is not None:
            notes.append(NOTE_ORDERS_STAGE)
        return MonthlyPurchasingResult(
            meta=ctx.meta(*notes),
            months=months,
            products=_monthly_products(rows, catalog, months),
        )


# ---------------------------------------------------------------------- expiry


@dataclass(frozen=True, slots=True)
class ExpiryBucket:
    """Lots expiring within ``up_to_days`` (and after the previous boundary)."""

    up_to_days: int
    lots: int
    money: tuple[Money, ...] | None


@dataclass(frozen=True, slots=True)
class ExpiredTotal:
    """Lots already past expiry that still hold stock."""

    lots: int
    money: tuple[Money, ...] | None


@dataclass(frozen=True, slots=True)
class ExpiringLot:  # pylint: disable=too-many-instance-attributes
    """One lot inside its item's alert window, or already expired."""

    lot_id: UUID
    lot_code: str
    place: Place
    expiry_date: date
    days_left: int
    quantity: Decimal
    status: str
    up_to_days: int | None
    money: tuple[Money, ...] | None


@dataclass(frozen=True, slots=True)
class ExpiryResult:
    """Expiry exposure for the lots on hand."""

    meta: ReadMeta
    buckets: tuple[ExpiryBucket, ...]
    expired: ExpiredTotal
    no_expiry_lots: int
    lot_count: int
    lots: tuple[ExpiringLot, ...]


class ExpiryHandler(_Reads):
    """``GET /v1/insights/expiry``. Behind the compliance module flag."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: InsightsReadCommand) -> ExpiryResult:
        """Value expiring per bucket, expired stock still on hand, and the lots to act on."""
        ctx = self._context(tenant_id=tenant_id, user_id=user_id, command=command, allowed_groups=EXPIRY_GROUPS)
        if not ctx.access.compliance_enabled:
            raise InsightsFeatureDisabledError(
                message="Expiry exposure needs the compliance module",
                details={"feature": "compliance_module_enabled"},
            )
        return self.exposure(ctx)

    def exposure(self, ctx: ReadContext, *, with_lots: bool = True) -> ExpiryResult:
        """The expiry read for an already-resolved context (the Overview reuses its own).

        ``with_lots`` is false for the Overview, which only reports the bucket totals.
        """
        configured = ctx.access.settings.distinct_values("expiry_buckets_days")
        include_feed = bool(ctx.access.settings.value("expiry_include_feed"))
        # One boundary list covers every item, so the buckets can be counted in SQL. Overrides
        # that differ by item fall back to walking the lots, which stays correct either way.
        if len(configured) == 1:
            return self._from_rollups(
                ctx, _days(next(iter(configured))), with_lots=with_lots, include_feed=include_feed
            )
        return self._from_lots(ctx, include_feed=include_feed)

    def _from_rollups(
        self, ctx: ReadContext, boundaries: tuple[int, ...], *, with_lots: bool, include_feed: bool
    ) -> ExpiryResult:
        """Expiry totals from the shared balance, without building a row per lot."""
        visible = ctx.access.can_see_cost
        today = ctx.as_of.date()
        totals, lots = self._query.expiry_rollups(
            tenant_id=ctx.tenant_id,
            scope=ctx.scope,
            as_of=ctx.as_of,
            today=today,
            boundaries=boundaries,
            limit=_limit(ctx.command) if with_lots else 0,
            include_feed=include_feed,
            expiring_only=ctx.command.expiring_only,
        )

        def count_of(bucket: int) -> int:
            return sum(row.lots for row in totals if row.bucket == bucket)

        def money_of(bucket: int) -> tuple[Money, ...] | None:
            return shown(
                sum_money((row.currency, row.value) for row in totals if row.bucket == bucket), visible=visible
            )

        return ExpiryResult(
            meta=ctx.meta(*((NOTE_UNCOSTED,) if any(row.currency is None for row in totals) else ())),
            buckets=tuple(ExpiryBucket(up_to_days=day, lots=count_of(day), money=money_of(day)) for day in boundaries),
            expired=ExpiredTotal(lots=count_of(-1), money=money_of(-1)),
            no_expiry_lots=count_of(-2),
            lot_count=sum(row.lots for row in totals if row.bucket not in (-2, None)),
            lots=tuple(
                _expiring_lot(
                    lot,
                    lot.expiry_date,
                    days_left=(lot.expiry_date - today).days,
                    up_to=next((day for day in boundaries if (lot.expiry_date - today).days <= day), None),
                    visible=visible,
                )
                for lot in lots
                if lot.expiry_date is not None
            ),
        )

    def _from_lots(self, ctx: ReadContext, *, include_feed: bool) -> ExpiryResult:
        """Expiry totals by walking every lot, when items do not share one boundary list."""
        visible = ctx.access.can_see_cost
        today = ctx.as_of.date()
        lots = self._query.lots_on_hand(tenant_id=ctx.tenant_id, scope=ctx.scope, as_of=ctx.as_of)
        bucketed: dict[int, list[LotRow]] = defaultdict(list)  # boundary days -> lots
        expired: list[LotRow] = []
        listed: list[tuple[int, LotRow, int | None]] = []  # days left, lot, bucket
        undated = 0
        boundaries_of: dict[tuple[UUID, str], tuple[int, ...]] = {}
        for lot in lots:
            if lot.expiry_date is None:
                undated += 1
                continue
            if not include_feed and lot.place.item_class == ITEM_CLASS_FEED_INGREDIENT:
                continue
            days_left = (lot.expiry_date - today).days
            item = (lot.place.item_id, lot.place.item_class)
            boundaries = boundaries_of.get(item)
            if boundaries is None:
                boundaries = boundaries_of[item] = _days(
                    ctx.access.settings.value("expiry_buckets_days", item_id=item[0], item_class=item[1])
                )
            up_to = next((day for day in boundaries if days_left <= day), None)
            if days_left < 0:
                expired.append(lot)
            elif up_to is not None:
                bucketed[up_to].append(lot)
            if days_left < 0 or up_to is not None:
                listed.append((days_left, lot, up_to))
        if ctx.command.expiring_only:
            listed = [row for row in listed if row[0] >= 0]
        shown_lots = heapq.nsmallest(
            _limit(ctx.command), listed, key=lambda found: (found[0], found[1].place.item_code, found[1].lot_code)
        )
        return ExpiryResult(
            meta=ctx.meta(*((NOTE_UNCOSTED,) if any(lot.currency is None for lot in lots) else ())),
            buckets=tuple(
                ExpiryBucket(
                    up_to_days=day,
                    lots=len(bucketed.get(day, ())),
                    money=shown(sum_money((lot.currency, lot.value) for lot in bucketed.get(day, ())), visible=visible),
                )
                for day in self._boundaries(ctx, bucketed)
            ),
            expired=ExpiredTotal(
                lots=len(expired),
                money=shown(sum_money((lot.currency, lot.value) for lot in expired), visible=visible),
            ),
            no_expiry_lots=undated,
            lot_count=len(listed),
            lots=tuple(
                _expiring_lot(lot, lot.expiry_date, days_left=days_left, up_to=up_to, visible=visible)
                for days_left, lot, up_to in shown_lots
                if lot.expiry_date is not None
            ),
        )

    @staticmethod
    def _boundaries(ctx: ReadContext, bucketed: dict[int, list[LotRow]]) -> tuple[int, ...]:
        """Every boundary any item can use, so empty buckets still show up as zero rows."""
        configured = ctx.access.settings.distinct_values("expiry_buckets_days")
        days = {day for boundaries in configured for day in _days(boundaries)}
        return tuple(sorted(days | set(bucketed)))


def _expiring_lot(lot: LotRow, expiry: date, *, days_left: int, up_to: int | None, visible: bool) -> ExpiringLot:
    return ExpiringLot(
        lot_id=lot.lot_id,
        lot_code=lot.lot_code,
        place=lot.place,
        expiry_date=expiry,
        days_left=days_left,
        quantity=lot.quantity,
        status="expired" if days_left < 0 else "expiring",
        up_to_days=up_to,
        money=shown(sum_money([(lot.currency, lot.value)]), visible=visible),
    )


# ---------------------------------------------------------------------- overview


@dataclass(frozen=True, slots=True)
class SpendKpi:
    """A spend figure against the previous equal range, with its trend."""

    movements: int
    money: tuple[MoneyDelta, ...] | None
    series: tuple[SeriesPoint, ...] | None


@dataclass(frozen=True, slots=True)
class ExcessKpi:
    """Stock above the days-of-cover limit."""

    places: int
    at_risk_places: int
    stock_out_places: int
    value: tuple[Money, ...] | None


@dataclass(frozen=True, slots=True)
class WasteKpi:
    """Waste against the previous range, and the rate against its target."""

    movements: int
    money: tuple[MoneyDelta, ...] | None
    rates: tuple[WasteRate, ...] | None


@dataclass(frozen=True, slots=True)
class ExpiringKpi:
    """Lots inside the first expiry boundary, plus expired stock still on hand."""

    first_boundary_days: int
    lots: int
    money: tuple[Money, ...] | None
    expired_lots: int


@dataclass(frozen=True, slots=True)
class ReportedMovement:
    """One KPI converted into the reporting currency. Missing rates are listed, not invented."""

    amount: Decimal | None
    unconverted: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReportedMoney:
    """Read-time totals in the tenant reporting currency. Original currency totals stay beside them."""

    currency: str
    received: ReportedMovement
    consumed: ReportedMovement
    waste: ReportedMovement


@dataclass(frozen=True, slots=True)
class OverviewResult:  # pylint: disable=too-many-instance-attributes
    """The management strip and the three short lists behind it."""

    meta: ReadMeta
    received: SpendKpi
    consumed: SpendKpi
    excess: ExcessKpi
    waste: WasteKpi
    expiring: ExpiringKpi | None
    top_overbought: tuple[CoverRow, ...]
    top_at_risk: tuple[CoverRow, ...]
    top_waste: tuple[WasteGroup, ...]
    comparisons: tuple[PurchaseComparison, ...]
    comparison_total: int
    turnover: tuple[TurnoverFigure, ...] | None = None
    reported: ReportedMoney | None = None


_TOP = 5


class OverviewHandler(_Reads):  # pylint: disable=too-many-locals
    """``GET /v1/insights/overview``."""

    def __init__(
        self,
        *,
        access: InsightsAccessResolver,
        query: InsightsQuery,
        expiry: ExpiryHandler,
        fx: Any | None = None,
    ) -> None:
        super().__init__(access=access, query=query)
        self._expiry = expiry
        self._fx = fx

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: InsightsReadCommand) -> OverviewResult:
        """Received spend, consumed cost, excess, waste, and expiring value, each against the previous range."""
        ctx = self._context(tenant_id=tenant_id, user_id=user_id, command=command, allowed_groups=OVERVIEW_GROUPS)
        visible = ctx.access.can_see_cost
        now, before, query = ctx.range, ctx.previous, self._query
        totals = query.ledger_totals(
            tenant_id=tenant_id, scope=ctx.scope, ranges=((now.start, now.end), (before.start, before.end))
        )
        series = (
            query.ledger_series(
                tenant_id=tenant_id,
                scope=ctx.scope,
                start=now.start,
                end=now.end,
                bucket=ctx.bucket,
                movement_types=(MOVEMENT_TYPE_RECEIPT, MOVEMENT_TYPE_CONSUMPTION),
            )
            if visible and ctx.bucket
            else None
        )
        waste_by_item = _over(query.waste_cost, ctx, tenant_id, now, group_by="item")
        positions = self._query.stock_on_hand(tenant_id=tenant_id, scope=ctx.scope, as_of=ctx.as_of)
        cover = analyse_cover(self._query, ctx, positions)

        def of(movement_type: str, range_index: int = 0) -> list[LedgerTotal]:
            return [t for t in totals if t.movement_type == movement_type and t.range_index == range_index]

        def money(movement_type: str, range_index: int = 0) -> tuple[Money, ...]:
            return sum_money((total.currency, total.amount) for total in of(movement_type, range_index))

        def spend(movement_type: str) -> SpendKpi:
            return SpendKpi(
                movements=sum(total.movements for total in of(movement_type)),
                money=money_deltas(money(movement_type), money(movement_type, 1)) if visible else None,
                series=series_points(series[movement_type]) if series is not None else None,
            )

        consumed_type = MOVEMENT_TYPE_RECEIPT if not ctx.access.consume_module_enabled else MOVEMENT_TYPE_CONSUMPTION
        consumed_money = money(consumed_type)
        uncosted = count_uncosted((total.currency, total.movements) for total in of(consumed_type))
        notes: tuple[str, ...] = ()
        if uncosted:
            notes = (*notes, NOTE_UNCOSTED)
        if not ctx.access.consume_module_enabled:
            notes = (*notes, NOTE_CONSUMPTION_FOLLOWS_RECEIPTS)
        notes = (*notes, NOTE_COMPARISON_PO_LINE)
        comparisons, comparison_total = _purchase_comparisons(
            query.purchase_line_facts(
                tenant_id=tenant_id, scope=ctx.scope, start=now.start, end=now.end, as_of=ctx.as_of
            ),
            visible=visible,
            consume_recorded=ctx.access.consume_module_enabled,
            limit=_limit(command),
        )
        waste_money = money(MOVEMENT_TYPE_WASTE)
        excess_rows = [row for row in cover if row.status == COVER_EXCESS]
        excess_value = sum_money(
            (found.currency, found.amount) for row in excess_rows for found in row.excess_value or ()
        )
        return OverviewResult(
            meta=ctx.meta(*notes),
            received=spend(MOVEMENT_TYPE_RECEIPT),
            consumed=spend(consumed_type),
            excess=ExcessKpi(
                places=len(excess_rows),
                at_risk_places=sum(1 for row in cover if row.status == COVER_AT_RISK),
                stock_out_places=sum(1 for row in cover if row.status == COVER_STOCK_OUT),
                value=shown(excess_value, visible=visible),
            ),
            waste=WasteKpi(
                movements=sum(total.movements for total in of(MOVEMENT_TYPE_WASTE)),
                money=money_deltas(waste_money, money(MOVEMENT_TYPE_WASTE, 1)) if visible else None,
                rates=_waste_rates(ctx, waste_money, consumed_money) if visible else None,
            ),
            expiring=self._expiring(ctx),
            top_overbought=tuple(mask_cover(row, visible=visible) for row in _top_excess(excess_rows)),
            top_at_risk=tuple(
                mask_cover(row, visible=visible)
                for row in [found for found in cover if found.status in (COVER_STOCK_OUT, COVER_AT_RISK)][:_TOP]
            ),
            top_waste=_waste_groups(waste_by_item.rows, visible=visible)[:_TOP],
            comparisons=comparisons,
            comparison_total=comparison_total,
            turnover=self._turnover(ctx, consumed_money) if visible else None,
            reported=self._reported(ctx, consumed_type) if visible else None,
        )

    def _expiring(self, ctx: ReadContext) -> ExpiringKpi | None:
        if not ctx.access.compliance_enabled:
            return None
        result = self._expiry.exposure(
            build_context(
                tenant_id=ctx.tenant_id,
                access=ctx.access,
                command=replace(ctx.command, as_of=ctx.as_of),
                allowed_groups=EXPIRY_GROUPS,
            ),
            with_lots=False,
        )
        first = (
            result.buckets[0].up_to_days
            if result.buckets
            else _days(ctx.access.settings.value("expiry_buckets_days"))[0]
        )
        within = [bucket for bucket in result.buckets if bucket.up_to_days == first]
        return ExpiringKpi(
            first_boundary_days=first,
            lots=sum(bucket.lots for bucket in within),
            money=(
                None
                if not ctx.access.can_see_cost
                else sum_money((money.currency, money.amount) for bucket in within for money in bucket.money or ())
            ),
            expired_lots=result.expired.lots,
        )

    def _turnover(self, ctx: ReadContext, consumed: tuple[Money, ...]) -> tuple[TurnoverFigure, ...]:
        samples: list[tuple[tuple[str, Decimal], ...]] = []
        for day in sample_dates(ctx.range.start, ctx.range.end):
            as_of = datetime.combine(day, time.max, tzinfo=UTC)
            positions = self._query.stock_on_hand(tenant_id=ctx.tenant_id, scope=ctx.scope, as_of=as_of)
            samples.append(tuple((row.currency, row.value) for row in positions if row.currency is not None))
        return turnover_ratios(tuple((row.currency, row.amount) for row in consumed), tuple(samples))

    def _reported(self, ctx: ReadContext, consumed_type: str) -> ReportedMoney | None:
        if self._fx is None:
            return None
        policy, rates = self._fx.quotes_for_read(tenant_id=ctx.tenant_id)
        if policy.reporting_currency is None:
            return None
        slices = self._query.valued_by_receipt_date(
            tenant_id=ctx.tenant_id, scope=ctx.scope, start=ctx.range.start, end=ctx.range.end
        )
        quotes = tuple(
            FxRateQuote(
                from_currency=row.from_currency,
                to_currency=row.to_currency,
                rate=row.rate,
                effective_on=row.effective_on,
                created_at=row.created_at,
            )
            for row in rates
        )
        target = policy.reporting_currency

        def movement(kind: str) -> ReportedMovement:
            converted = convert_total(slices, quotes, movement_type=kind, target=target)
            return ReportedMovement(amount=converted.amount, unconverted=converted.unconverted)

        return ReportedMoney(
            currency=target,
            received=movement(MOVEMENT_TYPE_RECEIPT),
            consumed=movement(consumed_type),
            waste=movement(MOVEMENT_TYPE_WASTE),
        )


def _top_excess(rows: list[CoverRow]) -> list[CoverRow]:
    """Largest excess first. Different currencies are not comparable, so rank by quantity above the limit."""
    return sorted(rows, key=lambda row: -row.excess_quantity)[:_TOP]
