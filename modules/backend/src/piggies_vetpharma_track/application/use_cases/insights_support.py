"""Shared building blocks for the Insights reads: context, money helpers, and cover analysis."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import cast
from uuid import UUID

from piggies_vetpharma_track.application.ports.insights import InsightsQuery, Place, SeriesRow, StockRow
from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccess, ScopeSummary
from piggies_vetpharma_track.domain.configuration import (
    COVER_BASES,
    COVER_BASIS_STOCK_POLICY,
    COVER_BASIS_TRACKING_WINDOW,
    COVER_BASIS_TRAILING_DAYS,
    ResolvedSetting,
)
from piggies_vetpharma_track.domain.insights import (
    DateRange,
    FactFilter,
    InsightsFilters,
    check_bucket,
    check_group_by,
    effective_filter,
    resolve_range,
)
from piggies_vetpharma_track.domain.insights.kpi import (
    COVER_AT_RISK,
    COVER_EXCESS,
    COVER_NO_RECENT_USE,
    COVER_OK,
    COVER_STOCK_OUT,
    assess_cover,
    average_daily_demand,
    normalise_cover_limits,
    percent_change,
    pro_rata_value,
)
from piggies_vetpharma_track.domain.ledger.movement import MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_RECEIPT

_ZERO = Decimal(0)

NOTE_ORDERS_SITE_GRAIN = "purchase_orders_are_site_grain"
NOTE_ORDERS_STAGE = "purchase_order_stage_uses_site_stage"
NOTE_UNCOSTED = "some_movements_have_no_lot_cost"
NOTE_SCENARIO = "cover_scenario_not_saved"
NOTE_CONSUMPTION_FOLLOWS_RECEIPTS = "consumption_follows_receipts"
NOTE_COMPARISON_PO_LINE = "purchase_line_comparison"

LEVEL_SCENARIO = "scenario"
LEVEL_POLICY = "stock_policy"
# Days per balance period when the tracking window sets the demand basis.
_PERIOD_DAYS: dict[str, int] = {"week": 7, "month": 30}


@dataclass(frozen=True, slots=True)
class CoverScenario:
    """Per-view cover thresholds for trying an idea. Never stored; ``None`` keeps the setting."""

    min_days: int | None = None
    max_days: int | None = None
    basis: str | None = None

    @property
    def is_set(self) -> bool:
        """True when any threshold is overridden for this view."""
        return self.min_days is not None or self.max_days is not None or self.basis is not None


@dataclass(frozen=True, slots=True)
class InsightsReadCommand:  # pylint: disable=too-many-instance-attributes
    """What the caller asked to see. Defaults come from the tenant's settings."""

    filters: InsightsFilters = InsightsFilters()
    start: date | None = None
    end: date | None = None
    group_by: str = "none"
    bucket: str | None = None
    limit: int = 50
    as_of: datetime | None = None
    statuses: tuple[str, ...] = ()
    scenario: CoverScenario = CoverScenario()
    expiring_only: bool = False


@dataclass(frozen=True, slots=True)
class Money:
    """An amount in one currency. Currencies are never added together."""

    currency: str
    amount: Decimal


@dataclass(frozen=True, slots=True)
class MoneyDelta:
    """An amount against the previous equal range."""

    currency: str
    amount: Decimal
    previous: Decimal
    change_pct: Decimal | None


@dataclass(frozen=True, slots=True)
class SeriesPoint:
    """One time bucket's amounts, per currency."""

    bucket_start: date
    money: tuple[Money, ...]


@dataclass(frozen=True, slots=True)
class ReadMeta:  # pylint: disable=too-many-instance-attributes
    """The envelope every Insights response carries: range, scope, and what was hidden."""

    as_of: datetime
    start: date
    end: date
    previous_start: date
    previous_end: date
    group_by: str
    bucket: str | None
    cost_visible: bool
    scope: ScopeSummary
    notes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReadContext:  # pylint: disable=too-many-instance-attributes
    """A validated request: who, over what range, with which effective filter."""

    tenant_id: UUID
    access: InsightsAccess
    scope: FactFilter
    range: DateRange
    previous: DateRange
    group_by: str
    bucket: str | None
    as_of: datetime
    command: InsightsReadCommand

    def meta(self, *notes: str) -> ReadMeta:
        """The response envelope."""
        return ReadMeta(
            as_of=self.as_of,
            start=self.range.start,
            end=self.range.end,
            previous_start=self.previous.start,
            previous_end=self.previous.end,
            group_by=self.group_by,
            bucket=self.bucket,
            cost_visible=self.access.can_see_cost,
            scope=self.access.summary,
            notes=tuple(dict.fromkeys((*notes, *((NOTE_SCENARIO,) if self.command.scenario.is_set else ())))),
        )


def _check_scenario(scenario: CoverScenario) -> None:
    """The same limits the catalog puts on the stored cover settings."""
    if scenario.basis is not None and scenario.basis not in COVER_BASES:
        raise ValueError(f"cover_basis must be one of {', '.join(COVER_BASES)}")
    if scenario.min_days is not None and not 0 <= scenario.min_days <= 365:
        raise ValueError("cover_min_days must be between 0 and 365")
    if scenario.max_days is not None and not 1 <= scenario.max_days <= 730:
        raise ValueError("cover_max_days must be between 1 and 730")


def build_context(
    *,
    tenant_id: UUID,
    access: InsightsAccess,
    command: InsightsReadCommand,
    allowed_groups: tuple[str, ...],
) -> ReadContext:
    """Validate ``command`` and intersect its filters with the caller's horizon.

    Raises ``ValueError`` for a bad range, grouping, or bucket and
    ``InsightsScopeForbiddenError`` for a site outside the horizon.
    """
    group_by = check_group_by(command.group_by, allowed=allowed_groups)
    bucket = check_bucket(command.bucket)
    _check_scenario(command.scenario)
    as_of = command.as_of or datetime.now(tz=UTC)
    resolved = resolve_range(
        start=command.start,
        end=command.end,
        today=as_of.date(),
        default_days=int(access.settings.value("insights_default_range_days")),
        max_days=int(access.settings.value("insights_max_range_days")),
    )
    # An unreadable horizon still runs the queries; an empty site list matches nothing.
    scope = effective_filter(access.scope, command.filters) or FactFilter(site_ids=())
    return ReadContext(
        tenant_id=tenant_id,
        access=access,
        scope=scope,
        range=resolved,
        previous=resolved.previous(),
        group_by=group_by,
        bucket=bucket,
        as_of=as_of,
        command=command,
    )


def sum_money(pairs: Iterable[tuple[str | None, Decimal]]) -> tuple[Money, ...]:
    """Total per currency. Amounts with no currency (uncosted) are left out, never priced at zero."""
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for currency, amount in pairs:
        if currency is not None:
            totals[currency] += amount
    return tuple(Money(currency=code, amount=totals[code]) for code in sorted(totals))


def count_uncosted(pairs: Iterable[tuple[str | None, int]]) -> int:
    """Movements that could not be priced because their lot has no receipt cost."""
    return sum(movements for currency, movements in pairs if currency is None)


def money_deltas(current: tuple[Money, ...], previous: tuple[Money, ...]) -> tuple[MoneyDelta, ...]:
    """Current against previous, per currency, including currencies present in only one range."""
    now = {money.currency: money.amount for money in current}
    before = {money.currency: money.amount for money in previous}
    return tuple(
        MoneyDelta(
            currency=code,
            amount=now.get(code, _ZERO),
            previous=before.get(code, _ZERO),
            change_pct=percent_change(now.get(code, _ZERO), before.get(code, _ZERO)),
        )
        for code in sorted({*now, *before})
    )


def series_points(rows: Iterable[SeriesRow]) -> tuple[SeriesPoint, ...]:
    """Group per-currency series rows into one point per bucket."""
    grouped: dict[date, list[tuple[str | None, Decimal]]] = defaultdict(list)
    for row in rows:
        grouped[row.bucket_start].append((row.currency, row.amount))
    return tuple(SeriesPoint(bucket_start=day, money=sum_money(grouped[day])) for day in sorted(grouped))


def shown(value: tuple[Money, ...], *, visible: bool) -> tuple[Money, ...] | None:
    """Money is omitted, not zeroed, when the caller cannot see it."""
    return value if visible else None


# ---------------------------------------------------------------------- cover analysis

_SEVERITY: dict[str, int] = {
    COVER_STOCK_OUT: 0,
    COVER_AT_RISK: 1,
    COVER_EXCESS: 2,
    COVER_NO_RECENT_USE: 3,
    COVER_OK: 4,
}


@dataclass(frozen=True, slots=True)
class CoverRow:  # pylint: disable=too-many-instance-attributes
    """Stock of one item at one site (or barn): how long it lasts, against which thresholds."""

    place: Place
    on_hand: Decimal
    daily_demand: Decimal
    cover_days: Decimal | None
    status: str
    excess_quantity: Decimal
    trailing_days: int
    min_days: Decimal
    max_days: Decimal
    min_level: str
    max_level: str
    demand_basis: str = COVER_BASIS_TRAILING_DAYS
    basis_level: str = "system"
    value: tuple[Money, ...] | None = None
    excess_value: tuple[Money, ...] | None = None


def _grain(place: Place, *, by_barn: bool) -> tuple[UUID, ...]:
    return (place.item_id, place.site_id, place.barn_id) if by_barn else (place.item_id, place.site_id)


def _demand_by_window(
    query: InsightsQuery,
    ctx: ReadContext,
    windows: Iterable[int],
    *,
    by_barn: bool,
) -> tuple[dict[int, dict[tuple[UUID, ...], Decimal]], dict[tuple[UUID, ...], Place]]:
    demand: dict[int, dict[tuple[UUID, ...], Decimal]] = {}
    places: dict[tuple[UUID, ...], Place] = {}
    end = ctx.as_of.date()
    for window in sorted(set(windows)):
        totals: dict[tuple[UUID, ...], Decimal] = defaultdict(Decimal)
        for row in query.movement_quantities(
            tenant_id=ctx.tenant_id,
            scope=ctx.scope,
            start=end - timedelta(days=window - 1),
            end=end,
            movement_type=(MOVEMENT_TYPE_CONSUMPTION if ctx.access.consume_module_enabled else MOVEMENT_TYPE_RECEIPT),
        ):
            key = _grain(row.place, by_barn=by_barn)
            totals[key] += row.quantity
            places.setdefault(key, row.place)
        demand[window] = dict(totals)
    return demand, places


@dataclass(frozen=True, slots=True)
class _Policy:
    demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal


def _policies(query: InsightsQuery, ctx: ReadContext, *, by_barn: bool) -> dict[tuple[UUID, ...], _Policy]:
    found: dict[tuple[UUID, ...], _Policy] = {}
    for row in query.stock_policies(tenant_id=ctx.tenant_id, scope=ctx.scope):
        key = _grain(row.place, by_barn=by_barn)
        known = found.get(key)
        found[key] = _Policy(
            demand=row.average_daily_demand + (known.demand if known else _ZERO),
            lead_time_days=max(row.lead_time_days, known.lead_time_days if known else _ZERO),
            safety_stock=row.safety_stock + (known.safety_stock if known else _ZERO),
        )
    return found


@dataclass(frozen=True, slots=True)
class _CoverRules:
    """What one place's cover is judged against, and where each rule came from."""

    basis: str
    basis_level: str
    window: int
    min_days: Decimal
    max_days: Decimal
    min_level: str
    max_level: str


class _CoverSettings:
    """Resolve the cover rules of each place: scenario, then the narrowest stored setting."""

    def __init__(self, ctx: ReadContext) -> None:
        self._settings = ctx.access.settings
        self._scenario = ctx.command.scenario
        self._period_days = _PERIOD_DAYS.get(ctx.access.granularity, 30)

    def _resolve(self, key: str, place: Place) -> ResolvedSetting:
        return self._settings.resolve(key, item_id=place.item_id, item_class=place.item_class, site_id=place.site_id)

    def windows(self) -> set[int]:
        """Every trailing window any place can use, so demand is read once per window.

        Trailing days are always read: a stock-policy basis falls back to them where no policy exists.
        """
        settings = self._settings
        windows = {int(cast("int", value)) for value in settings.distinct_values("cover_trailing_days")}
        if COVER_BASIS_TRACKING_WINDOW in self._bases():
            lookbacks = {int(cast("int", value)) for value in settings.distinct_values("tracking_lookback_periods")}
            windows |= {lookback * self._period_days for lookback in lookbacks}
        return windows

    def _bases(self) -> set[object]:
        if self._scenario.basis:
            return {self._scenario.basis}
        return set(self._settings.distinct_values("cover_demand_basis"))

    def needs_policies(self) -> bool:
        """True when any place could read its demand or minimum from a stock policy."""
        return COVER_BASIS_STOCK_POLICY in self._bases() or True in self._settings.distinct_values(
            "cover_use_policy_lead_time"
        )

    def rules(self, place: Place, policy: _Policy | None) -> _CoverRules:
        """The basis, window, and limits for ``place``."""
        scenario = self._scenario
        basis_setting = self._resolve("cover_demand_basis", place)
        basis = scenario.basis or str(basis_setting.value)
        basis_level = LEVEL_SCENARIO if scenario.basis else basis_setting.level
        if basis == COVER_BASIS_TRACKING_WINDOW:
            window = int(cast("int", self._resolve("tracking_lookback_periods", place).value)) * self._period_days
        else:
            window = int(cast("int", self._resolve("cover_trailing_days", place).value))
        if basis == COVER_BASIS_STOCK_POLICY and policy is None:
            basis = COVER_BASIS_TRAILING_DAYS
        low = self._resolve("cover_min_days", place)
        high = self._resolve("cover_max_days", place)
        min_days = Decimal(scenario.min_days) if scenario.min_days is not None else Decimal(str(low.value))
        max_days = Decimal(scenario.max_days) if scenario.max_days is not None else Decimal(str(high.value))
        min_level = LEVEL_SCENARIO if scenario.min_days is not None else low.level
        max_level = LEVEL_SCENARIO if scenario.max_days is not None else high.level
        min_days, max_days = normalise_cover_limits(min_days, max_days)
        return _CoverRules(
            basis=basis,
            basis_level=basis_level,
            window=window,
            min_days=min_days,
            max_days=max_days,
            min_level=min_level,
            max_level=max_level,
        )

    def uses_policy_lead_time(self, place: Place) -> bool:
        """Whether a stock policy's lead time and safety stock may set this place's minimum."""
        return self._scenario.min_days is None and bool(self._resolve("cover_use_policy_lead_time", place).value)


def _policy_minimum(rules: _CoverRules, policy: _Policy, daily: Decimal) -> _CoverRules:
    """Lead time plus safety stock expressed in days of demand. Needs demand to convert."""
    if daily <= 0:
        return rules
    minimum = policy.lead_time_days + policy.safety_stock / daily
    min_days, max_days = normalise_cover_limits(minimum, rules.max_days)
    return replace(rules, min_days=min_days, max_days=max_days, min_level=LEVEL_POLICY)


def analyse_cover(  # pylint: disable=too-many-locals
    query: InsightsQuery,
    ctx: ReadContext,
    positions: tuple[StockRow, ...],
    *,
    by_barn: bool = False,
) -> tuple[CoverRow, ...]:
    """Classify every item that has stock or recent use, using per-item/site/class thresholds.

    Each place resolves its own demand basis, window, minimum, and maximum, so an
    override for a vaccine class or one site changes only the rows it covers. The
    demand query runs once per distinct window (normally one) and stock policies are
    read only when a setting can use them.
    """
    cover = _CoverSettings(ctx)
    demand, demand_places = _demand_by_window(query, ctx, cover.windows(), by_barn=by_barn)
    policies = _policies(query, ctx, by_barn=by_barn) if cover.needs_policies() else {}

    held: dict[tuple[UUID, ...], list[StockRow]] = defaultdict(list)
    places = dict(demand_places)
    for row in positions:
        key = _grain(row.place, by_barn=by_barn)
        held[key].append(row)
        places.setdefault(key, row.place)

    rows: list[CoverRow] = []
    for key, place in places.items():
        policy = policies.get(key)
        rules = cover.rules(place, policy)
        if rules.basis == COVER_BASIS_STOCK_POLICY and policy is not None:
            daily = policy.demand
        else:
            daily = average_daily_demand(demand.get(rules.window, {}).get(key, _ZERO), rules.window)
        if policy is not None and cover.uses_policy_lead_time(place):
            rules = _policy_minimum(rules, policy, daily)
        stock = held.get(key, [])
        on_hand = sum((row.quantity for row in stock), _ZERO)
        verdict = assess_cover(on_hand=on_hand, daily_demand=daily, min_days=rules.min_days, max_days=rules.max_days)
        value = sum_money((row.currency, row.value) for row in stock)
        rows.append(
            CoverRow(
                place=place,
                on_hand=on_hand,
                daily_demand=daily,
                cover_days=verdict.cover_days,
                status=verdict.status,
                excess_quantity=verdict.excess_quantity,
                trailing_days=rules.window,
                min_days=rules.min_days,
                max_days=rules.max_days,
                min_level=rules.min_level,
                max_level=rules.max_level,
                demand_basis=rules.basis,
                basis_level=rules.basis_level,
                value=value,
                excess_value=tuple(
                    Money(
                        currency=money.currency,
                        amount=pro_rata_value(money.amount, part=verdict.excess_quantity, whole=on_hand),
                    )
                    for money in value
                ),
            )
        )
    return tuple(sorted(rows, key=_cover_order))


def _cover_order(row: CoverRow) -> tuple[int, Decimal, str, str]:
    """Most urgent first: stock-outs by demand, at-risk by least cover, excess by most excess."""
    if row.status == COVER_STOCK_OUT:
        rank = -row.daily_demand
    elif row.status == COVER_EXCESS:
        rank = -row.excess_quantity
    else:
        rank = row.cover_days if row.cover_days is not None else _ZERO
    return (_SEVERITY[row.status], rank, row.place.item_code, row.place.site_code)


def mask_cover(row: CoverRow, *, visible: bool) -> CoverRow:
    """Drop the money from a cover row when the caller cannot see it."""
    return row if visible else replace(row, value=None, excess_value=None)
