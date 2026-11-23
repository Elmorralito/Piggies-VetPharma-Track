"""Purchase-order, receiving, and consumption tracker: rolling-baseline alerts per item and site or barn.

The horizon is the same one Insights resolves (live grants, then the stored scope mode
and rules), so a user restricted to one barn or to medical products sees only that here
too. The band rules resolve per row, narrowest first (item, item class, site, tenant),
so an override for one product or site changes only the rows it covers.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from piggies_vetpharma_track.application.ports.consumption_tracking import (
    GRAIN_BARN,
    GRAIN_SITE,
    TRACKING_GRAINS,
    ConsumptionTrackingQuery,
    TrackingPeriodTotal,
    TrackingScope,
)
from piggies_vetpharma_track.application.ports.insights import InsightsQuery
from piggies_vetpharma_track.application.use_cases.insights_access import (
    InsightsAccess,
    InsightsAccessResolver,
    ScopeSummary,
)
from piggies_vetpharma_track.application.use_cases.insights_support import (
    NOTE_CONSUMPTION_FOLLOWS_RECEIPTS,
    NOTE_ORDERS_SITE_GRAIN,
    NOTE_ORDERS_STAGE,
)
from piggies_vetpharma_track.domain.configuration import TRACKING_METRICS
from piggies_vetpharma_track.domain.consumption_tracking import (
    TRACKING_ALERT_STATUSES,
    TRACKING_STATUS_ABOVE,
    TRACKING_STATUS_BELOW,
    TRACKING_STATUS_INSUFFICIENT_HISTORY,
    MetricEvaluation,
    TrackingWindow,
    evaluate_metric,
    lookback_period_starts,
    period_start,
    shift_period,
)
from piggies_vetpharma_track.domain.consumption_tracking.band import compute_band
from piggies_vetpharma_track.domain.consumption_tracking.span import DisplaySpan, resolve_chart_span
from piggies_vetpharma_track.domain.feed_mill import compute_consume_purchase_ratio
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.insights import FactFilter, InsightsFilters, effective_filter
from piggies_vetpharma_track.domain.ledger.movement import MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_RECEIPT

_ZERO = Decimal(0)
_BAND_KEYS = (
    "tracking_lookback_periods",
    "tracking_tolerance_mode",
    "tracking_tolerance_value",
    "tracking_metrics_alerting",
)


@dataclass(frozen=True, slots=True)
class ListConsumptionTrackingCommand:  # pylint: disable=too-many-instance-attributes
    """``period_offset`` 0 = current (in progress), 1 = last complete period.

    ``grain`` is ``site`` (default) or ``barn``. Purchase orders are site grain, so barn rows
    carry no ordered metric.

    Chart span is independent of the alert lookback: a preset (``chart_count`` of
    ``chart_unit``) or an inclusive ``chart_from``/``chart_to`` range.
    ``chart_bucket`` may be finer than the window (e.g. weekly points across 6 months).
    """

    period_offset: int = 0
    site_id: UUID | None = None
    barn_id: UUID | None = None
    item_id: UUID | None = None
    grain: str = GRAIN_SITE
    alerts_only: bool = False
    limit: int = 500
    as_of: datetime | None = None
    chart_unit: str | None = None
    chart_count: int | None = None
    chart_from: date | None = None
    chart_to: date | None = None
    chart_bucket: str | None = None


@dataclass(frozen=True, slots=True)
class PeriodQuantity:
    """Quantity in one historical period."""

    period_start: date
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class ChartMetricBand:
    """Rolling baseline for one metric in one chart bucket."""

    baseline: Decimal | None = None
    lower: Decimal | None = None
    upper: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ChartPoint:  # pylint: disable=too-many-instance-attributes
    """One bucket of the chart window, with optional rolling bands per metric. ``ordered`` is unset at barn grain."""

    period_start: date
    ordered: Decimal | None
    received: Decimal
    consumed: Decimal
    ratio: Decimal | None = None
    ordered_band: ChartMetricBand = ChartMetricBand()
    received_band: ChartMetricBand = ChartMetricBand()
    consumed_band: ChartMetricBand = ChartMetricBand()
    ratio_band: ChartMetricBand = ChartMetricBand()


@dataclass(frozen=True, slots=True)
class TrackedMetric:
    """Evaluated metric plus the history that fed its baseline."""

    evaluation: MetricEvaluation
    history: tuple[PeriodQuantity, ...]


@dataclass(frozen=True, slots=True)
class BandRules:
    """The band one row is judged against, the metrics that may alert, and where each rule came from."""

    window: TrackingWindow
    alerting: tuple[str, ...]
    levels: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class TrackingRow:  # pylint: disable=too-many-instance-attributes
    """Ordered, received, and consumed evaluation for one item at one site or barn."""

    scope: TrackingScope
    period_start: date
    period_end: date
    period_complete: bool
    ordered: TrackedMetric | None
    consumed: TrackedMetric
    received: TrackedMetric
    received_from_suppliers: Decimal
    received_from_transfers: Decimal
    band: BandRules
    ratio: TrackedMetric | None = None
    chart: tuple[ChartPoint, ...] = ()

    def metrics(self) -> tuple[tuple[str, TrackedMetric], ...]:
        """The metrics this row has, by name (no ordered metric at barn grain)."""
        found = (
            ("ordered", self.ordered),
            ("received", self.received),
            ("consumed", self.consumed),
            ("consumption_purchase_ratio", self.ratio),
        )
        return tuple((name, metric) for name, metric in found if metric is not None)

    def alerts(self) -> tuple[tuple[str, str], ...]:
        """``(metric, status)`` for every alerting metric outside its band. Silenced metrics never alert."""
        return tuple(
            (name, metric.evaluation.status)
            for name, metric in self.metrics()
            if name in self.band.alerting and metric.evaluation.status in TRACKING_ALERT_STATUSES
        )

    @property
    def has_alert(self) -> bool:
        """True when any alerting metric is outside its band."""
        return bool(self.alerts())


@dataclass(frozen=True, slots=True)
class ListConsumptionTrackingResult:  # pylint: disable=too-many-instance-attributes
    """Rows plus the tenant-wide window, the horizon, and the chart span, when one was requested."""

    window: TrackingWindow
    items: tuple[TrackingRow, ...]
    grain: str = GRAIN_SITE
    scope: ScopeSummary | None = None
    notes: tuple[str, ...] = ()
    chart_unit: str | None = None
    chart_from: date | None = None
    chart_to: date | None = None


@dataclass(frozen=True, slots=True)
class MetricAlertCount:
    """Rows where one metric is above (current period) or below (last complete period) its band."""

    metric: str
    above: int
    below: int


@dataclass(frozen=True, slots=True)
class TrackingSummary:  # pylint: disable=too-many-instance-attributes
    """The Panel's cards: counts only, no rows or charts.

    ``above`` counts the current period (an overshoot is conclusive mid-period), ``below`` the
    last complete period (a shortfall is only conclusive once the period is over).
    ``replenishment_drafts`` is ``None`` when the replenishment module is off.
    """

    window: TrackingWindow
    grain: str
    scope: ScopeSummary
    notes: tuple[str, ...]
    rows: int
    above: int
    below: int
    insufficient_history: int
    by_metric: tuple[MetricAlertCount, ...]
    stock_outs: int
    replenishment_drafts: int | None


def _wants_chart(command: ListConsumptionTrackingCommand) -> bool:
    has_range = command.chart_from is not None or command.chart_to is not None
    has_preset = command.chart_count is not None or (command.chart_unit is not None and not has_range)
    if has_range and command.chart_count is not None:
        raise ValueError("choose a chart preset or a date range, not both")
    if has_range and (command.chart_from is None or command.chart_to is None):
        raise ValueError("chart date range needs both start and end")
    if has_preset and (command.chart_unit is None or command.chart_count is None):
        raise ValueError("chart preset needs a unit and a length of 1, 3, or 6")
    if command.chart_bucket is not None and not (has_range or has_preset):
        raise ValueError("chart bucket needs a window preset or a date range")
    return has_range or has_preset


def _zero_total(scope: TrackingScope) -> TrackingPeriodTotal:
    """Placeholder so a scope that only appears in the chart window still gets an alert row."""
    return TrackingPeriodTotal(
        scope=scope,
        period_start=date.min,
        ordered=_ZERO,
        consumed=_ZERO,
        received_from_suppliers=_ZERO,
        received_from_transfers=_ZERO,
    )


def _metric_band(
    history: list[Decimal],
    *,
    lookback: int,
    window: TrackingWindow,
) -> ChartMetricBand:
    if len(history) < lookback:
        return ChartMetricBand()
    band = compute_band(
        history[-lookback:],
        tolerance_mode=window.tolerance_mode,
        tolerance_value=window.tolerance_value,
    )
    return ChartMetricBand(baseline=band.baseline, lower=band.lower, upper=band.upper)


def _chart_points(  # pylint: disable=too-many-locals
    totals: dict[date, TrackingPeriodTotal],
    span: DisplaySpan,
    *,
    window: TrackingWindow,
    with_orders: bool,
) -> tuple[ChartPoint, ...]:
    """Visible buckets plus a trailing rolling band using the row's lookback."""
    lookback = window.lookback_periods
    preamble = tuple(shift_period(span.first, span.unit, -offset) for offset in range(lookback, 0, -1))
    timeline = (*preamble, *span.starts)
    ordered_hist: list[Decimal] = []
    received_hist: list[Decimal] = []
    consumed_hist: list[Decimal] = []
    ratio_hist: list[Decimal] = []
    points: list[ChartPoint] = []
    visible = set(span.starts)
    for start in timeline:
        total = totals.get(start)
        ordered = total.ordered if total is not None else _ZERO
        received = total.received if total is not None else _ZERO
        consumed = total.consumed if total is not None else _ZERO
        ratio = compute_consume_purchase_ratio(consumed_weight=consumed, received_weight=received)
        if start in visible:
            points.append(
                ChartPoint(
                    period_start=start,
                    ordered=ordered if with_orders else None,
                    received=received,
                    consumed=consumed,
                    ratio=ratio,
                    ordered_band=(
                        _metric_band(ordered_hist, lookback=lookback, window=window)
                        if with_orders
                        else ChartMetricBand()
                    ),
                    received_band=_metric_band(received_hist, lookback=lookback, window=window),
                    consumed_band=_metric_band(consumed_hist, lookback=lookback, window=window),
                    ratio_band=_metric_band(ratio_hist, lookback=lookback, window=window),
                )
            )
        ordered_hist.append(ordered)
        received_hist.append(received)
        consumed_hist.append(consumed)
        if ratio is not None:
            ratio_hist.append(ratio)
    return tuple(points)


def _resolve_span_for_sites(
    command: ListConsumptionTrackingCommand,
    as_of: datetime,
    rows: list[TrackingRow],
) -> tuple[DisplaySpan, str]:
    """Build a probe span (for the SQL window) and return the bucket unit."""
    if command.chart_from is not None and command.chart_to is not None:
        span = resolve_chart_span(
            today=as_of.date(),
            window_unit=command.chart_unit,
            count=None,
            start=command.chart_from,
            end=command.chart_to,
            bucket=command.chart_bucket,
        )
        return span, span.unit
    local = as_of.astimezone(_site_zone(rows[0].scope.site_timezone if rows else "UTC")).date()
    span = resolve_chart_span(
        today=local,
        window_unit=command.chart_unit,
        count=command.chart_count,
        start=None,
        end=None,
        bucket=command.chart_bucket,
    )
    return span, span.unit


def _scopes_absent_from(
    rows: list[TrackingRow],
    scopes: dict[tuple[UUID, UUID], TrackingScope],
) -> list[tuple[UUID, UUID]]:
    known = {row.scope.key for row in rows}
    return [key for key in scopes if key not in known]


def _index_chart_totals(
    rows: list[TrackingRow],
    totals: Sequence[TrackingPeriodTotal],
) -> tuple[dict[tuple[UUID, UUID], dict[date, TrackingPeriodTotal]], dict[tuple[UUID, UUID], TrackingScope]]:
    by_scope: dict[tuple[UUID, UUID], dict[date, TrackingPeriodTotal]] = defaultdict(dict)
    scopes = {row.scope.key: row.scope for row in rows}
    for total in totals:
        by_scope[total.scope.key][total.period_start] = total
        scopes.setdefault(total.scope.key, total.scope)
    return by_scope, scopes


def _chart_bounds(rows: list[TrackingRow]) -> tuple[date | None, date | None]:
    """First and last visible chart bucket, from the first row (every row shares the span)."""
    if rows and rows[0].chart:
        return rows[0].chart[0].period_start, rows[0].chart[-1].period_start
    return None, None


def _history_since(as_of: datetime, granularity: str, lookback: int, period_offset: int) -> datetime:
    """Start of the SQL window: the first period the longest baseline needs, one more day early.

    Site-local dates sit within ±1 day of UTC, so starting early covers every time zone.
    """
    first_period = shift_period(
        period_start(as_of.date() - timedelta(days=1), granularity),
        granularity,
        -(lookback + period_offset),
    )
    return datetime.combine(first_period - timedelta(days=1), datetime.min.time(), tzinfo=UTC)


def _site_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        return ZoneInfo("UTC")


def _tenant_window(access: InsightsAccess) -> TrackingWindow:
    settings = access.settings
    return TrackingWindow(
        granularity=access.granularity,
        lookback_periods=int(cast("int", settings.value("tracking_lookback_periods"))),
        tolerance_mode=str(settings.value("tracking_tolerance_mode")),
        tolerance_value=Decimal(str(settings.value("tracking_tolerance_value"))),
    )


def _longest_lookback(access: InsightsAccess) -> int:
    return max(int(cast("int", value)) for value in access.settings.distinct_values("tracking_lookback_periods"))


def _notes(facts: FactFilter, grain: str, *, consume_enabled: bool) -> tuple[str, ...]:
    notes: list[str] = []
    if grain == GRAIN_BARN or facts.barn_ids is not None:
        notes.append(NOTE_ORDERS_SITE_GRAIN)
    if facts.stage_ids is not None and grain == GRAIN_SITE:
        notes.append(NOTE_ORDERS_STAGE)
    if not consume_enabled:
        notes.append(NOTE_CONSUMPTION_FOLLOWS_RECEIPTS)
    return tuple(notes)


def _consumed_as_received(
    totals: Sequence[TrackingPeriodTotal], *, consume_enabled: bool
) -> tuple[TrackingPeriodTotal, ...]:
    """Use is not recorded, so the received quantity is the consumed quantity."""
    if consume_enabled:
        return tuple(totals)
    return tuple(replace(total, consumed=total.received) for total in totals)


class _BandResolver:
    """Per-row band rules, cached by subject (item, class, site)."""

    def __init__(self, access: InsightsAccess) -> None:
        self._access = access
        self._cache: dict[tuple[UUID, str, UUID], BandRules] = {}

    @property
    def consume_module_enabled(self) -> bool:
        """False when the organization does not record use, so consumption follows receipts."""
        return self._access.consume_module_enabled

    @property
    def granularity(self) -> str:
        """The tenant's period length (never overridden: one chart and one period per response)."""
        return self._access.granularity

    @property
    def longest_lookback(self) -> int:
        """The longest lookback any row can use, so one read covers every baseline."""
        return _longest_lookback(self._access)

    def rules(self, scope: TrackingScope) -> BandRules:
        """The band and alerting metrics for one row."""
        subject = (scope.item_id, scope.item_class, scope.site_id)
        known = self._cache.get(subject)
        if known is not None:
            return known
        settings = self._access.settings
        resolved = {
            key: settings.resolve(
                key, item_id=scope.item_id, item_class=scope.item_class or None, site_id=scope.site_id
            )
            for key in _BAND_KEYS
        }
        alerting = resolved["tracking_metrics_alerting"].value
        rules = BandRules(
            window=TrackingWindow(
                granularity=self._access.granularity,
                lookback_periods=int(cast("int", resolved["tracking_lookback_periods"].value)),
                tolerance_mode=str(resolved["tracking_tolerance_mode"].value),
                tolerance_value=Decimal(str(resolved["tracking_tolerance_value"].value)),
            ),
            alerting=tuple(
                metric
                for metric in (tuple(cast("Sequence[str]", alerting)) if alerting is not None else TRACKING_METRICS)
                if self._access.consume_module_enabled or metric not in {"consumed", "consumption_purchase_ratio"}
            ),
            levels=tuple((key, value.level) for key, value in resolved.items()),
        )
        self._cache[subject] = rules
        return rules


class ListConsumptionTrackingHandler:
    """Derive rolling baselines from ledger history at read time (nothing is stored)."""

    def __init__(
        self,
        *,
        query: ConsumptionTrackingQuery,
        access: InsightsAccessResolver,
        facts: InsightsQuery | None = None,
    ) -> None:
        self._query = query
        self._access = access
        self._facts = facts

    @staticmethod
    def _horizon(
        access: InsightsAccess,
        *,
        site_id: UUID | None,
        barn_id: UUID | None,
        item_id: UUID | None,
        grain: str,
    ) -> FactFilter | None:
        """The caller's horizon narrowed by the request. ``None`` reads nothing.

        An explicit ``site_id`` outside the horizon is refused rather than silently
        returning nothing, so a wrong link is visible to the caller.
        """
        if grain not in TRACKING_GRAINS:
            raise ValueError(f"grain must be one of {', '.join(TRACKING_GRAINS)}")
        if site_id is not None and not access.scope.allows_site(site_id):
            raise AuthorizationError(
                message="No access to the stock balance of this farm/site",
                details={"site_id": str(site_id)},
            )
        return effective_filter(
            access.scope,
            InsightsFilters(
                site_ids=frozenset({site_id}) if site_id else frozenset(),
                barn_ids=frozenset({barn_id}) if barn_id else frozenset(),
                item_ids=frozenset({item_id}) if item_id else frozenset(),
            ),
        )

    def handle(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: ListConsumptionTrackingCommand,
    ) -> ListConsumptionTrackingResult:
        """Rows for the horizon ``user_id`` may read; an empty horizon returns no rows."""
        access = self._access.resolve_balance(tenant_id=tenant_id, user_id=user_id)
        facts = self._horizon(
            access, site_id=command.site_id, barn_id=command.barn_id, item_id=command.item_id, grain=command.grain
        )
        window = _tenant_window(access)
        if facts is None:
            return ListConsumptionTrackingResult(window=window, items=(), grain=command.grain, scope=access.summary)
        as_of = command.as_of or datetime.now(tz=UTC)
        bands = _BandResolver(access)
        rows = self._rows(
            tenant_id=tenant_id,
            facts=facts,
            grain=command.grain,
            bands=bands,
            as_of=as_of,
            offsets=(command.period_offset,),
        )[command.period_offset]
        chart_unit: str | None = None
        if _wants_chart(command):
            rows, chart_unit = self._attach_chart(
                rows,
                tenant_id=tenant_id,
                command=command,
                facts=facts,
                bands=bands,
                as_of=as_of,
            )
        chart_from, chart_to = _chart_bounds(rows)
        if command.alerts_only:
            rows = [row for row in rows if row.has_alert]
        rows.sort(key=lambda row: (not row.has_alert, row.scope.item_code, row.scope.site_code, row.scope.barn_code))
        return ListConsumptionTrackingResult(
            window=window,
            items=tuple(rows[: command.limit]),
            grain=command.grain,
            scope=access.summary,
            notes=_notes(facts, command.grain, consume_enabled=access.consume_module_enabled),
            chart_unit=chart_unit,
            chart_from=chart_from,
            chart_to=chart_to,
        )

    def summarize(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: ListConsumptionTrackingCommand,
    ) -> TrackingSummary:
        """Counts for the Panel: alerts, rows without a baseline, stock-outs, and pending drafts.

        One ledger read covers both the current and the last complete period.
        """
        access = self._access.resolve_balance(tenant_id=tenant_id, user_id=user_id)
        facts = self._horizon(
            access, site_id=command.site_id, barn_id=command.barn_id, item_id=command.item_id, grain=command.grain
        )
        window = _tenant_window(access)
        if facts is None:
            return TrackingSummary(
                window=window,
                grain=command.grain,
                scope=access.summary,
                notes=(),
                rows=0,
                above=0,
                below=0,
                insufficient_history=0,
                by_metric=tuple(MetricAlertCount(metric=name, above=0, below=0) for name in TRACKING_METRICS),
                stock_outs=0,
                replenishment_drafts=0 if access.replenishment_enabled else None,
            )
        as_of = command.as_of or datetime.now(tz=UTC)
        evaluated = self._rows(
            tenant_id=tenant_id,
            facts=facts,
            grain=command.grain,
            bands=_BandResolver(access),
            as_of=as_of,
            offsets=(0, 1),
            keep_history=False,
        )
        current, previous = evaluated[0], evaluated[1]
        above = {name: 0 for name in TRACKING_METRICS}
        below = {name: 0 for name in TRACKING_METRICS}
        for row in current:
            for name, status in row.alerts():
                above[name] += status == TRACKING_STATUS_ABOVE
        for row in previous:
            for name, status in row.alerts():
                below[name] += status == TRACKING_STATUS_BELOW
        return TrackingSummary(
            window=window,
            grain=command.grain,
            scope=access.summary,
            notes=_notes(facts, command.grain, consume_enabled=access.consume_module_enabled),
            rows=len(current),
            above=sum(any(status == TRACKING_STATUS_ABOVE for _, status in row.alerts()) for row in current),
            below=sum(any(status == TRACKING_STATUS_BELOW for _, status in row.alerts()) for row in previous),
            insufficient_history=sum(
                any(metric.evaluation.status == TRACKING_STATUS_INSUFFICIENT_HISTORY for _, metric in row.metrics())
                for row in current
            ),
            by_metric=tuple(
                MetricAlertCount(metric=name, above=above[name], below=below[name]) for name in TRACKING_METRICS
            ),
            stock_outs=self._stock_outs(
                tenant_id=tenant_id, access=access, facts=facts, grain=command.grain, as_of=as_of
            ),
            replenishment_drafts=(
                self._query.pending_drafts(tenant_id=tenant_id, scope=facts) if access.replenishment_enabled else None
            ),
        )

    def _stock_outs(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        access: InsightsAccess,
        facts: FactFilter,
        grain: str,
        as_of: datetime,
    ) -> int:
        """Places with nothing on hand that were used within their trailing cover window."""
        if self._facts is None:
            return 0

        def place(item_id: UUID, site_id: UUID, barn_id: UUID) -> tuple[UUID, UUID]:
            return (item_id, barn_id if grain == GRAIN_BARN else site_id)

        on_hand = self._query.on_hand_by_place(tenant_id=tenant_id, scope=facts, grain=grain, as_of=as_of)
        settings = access.settings
        windows = sorted({int(cast("int", value)) for value in settings.distinct_values("cover_trailing_days")})
        end = as_of.date()
        used: set[tuple[UUID, UUID]] = set()
        for days in windows:
            for row in self._facts.movement_quantities(
                tenant_id=tenant_id,
                scope=facts,
                start=end - timedelta(days=days - 1),
                end=end,
                movement_type=(MOVEMENT_TYPE_CONSUMPTION if access.consume_module_enabled else MOVEMENT_TYPE_RECEIPT),
            ):
                wanted = settings.value(
                    "cover_trailing_days",
                    item_id=row.place.item_id,
                    item_class=row.place.item_class,
                    site_id=row.place.site_id,
                )
                if int(cast("int", wanted)) == days and row.quantity > 0:
                    used.add(place(row.place.item_id, row.place.site_id, row.place.barn_id))
        return sum(1 for key in used if on_hand.get(key, _ZERO) <= 0)

    def _rows(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        facts: FactFilter,
        grain: str,
        bands: _BandResolver,
        as_of: datetime,
        offsets: tuple[int, ...],
        keep_history: bool = True,
    ) -> dict[int, list[TrackingRow]]:
        """Evaluate every item and place for each period offset, from one ledger read.

        ``keep_history`` is false for the summary, which only counts statuses and does not
        return the per-period quantities.
        """
        granularity = bands.granularity
        since = _history_since(as_of, granularity, bands.longest_lookback, max(offsets))
        totals = _consumed_as_received(
            self._query.period_totals(
                tenant_id=tenant_id,
                granularity=granularity,
                since=since,
                until=as_of,
                scope=facts,
                grain=grain,
            ),
            consume_enabled=bands.consume_module_enabled,
        )
        first_activity = self._query.first_activity_dates(tenant_id=tenant_id, scope=facts, grain=grain, as_of=as_of)
        grouped: dict[tuple[UUID, UUID], list[TrackingPeriodTotal]] = defaultdict(list)
        for total in totals:
            grouped[total.scope.key].append(total)
        return {
            offset: [
                self._evaluate(
                    scope_totals,
                    band=bands.rules(scope_totals[0].scope),
                    as_of=as_of,
                    period_offset=offset,
                    first_activity=first_activity.get(key),
                    with_orders=grain == GRAIN_SITE,
                    keep_history=keep_history,
                )
                for key, scope_totals in grouped.items()
            ]
            for offset in offsets
        }

    def _attach_chart(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        rows: list[TrackingRow],
        *,
        tenant_id: UUID,
        command: ListConsumptionTrackingCommand,
        facts: FactFilter,
        bands: _BandResolver,
        as_of: datetime,
    ) -> tuple[list[TrackingRow], str]:
        """Fill each row's chart buckets. Returns rows and the bucket unit actually used."""
        probe, query_unit = _resolve_span_for_sites(command, as_of, rows)
        shared = probe if command.chart_from is not None else None
        # Pull lookback buckets before the window so the first visible points get a band.
        first = shift_period(probe.first, query_unit, -bands.longest_lookback)
        until = datetime.combine(
            shift_period(probe.last, query_unit, 1) + timedelta(days=1),
            datetime.min.time(),
            tzinfo=UTC,
        )
        totals = _consumed_as_received(
            self._query.period_totals(
                tenant_id=tenant_id,
                granularity=query_unit,
                since=datetime.combine(first - timedelta(days=1), datetime.min.time(), tzinfo=UTC),
                until=max(as_of, until),
                scope=facts,
                grain=command.grain,
            ),
            consume_enabled=bands.consume_module_enabled,
        )
        by_scope, scopes = _index_chart_totals(rows, totals)
        with_orders = command.grain == GRAIN_SITE
        extras = [
            self._evaluate(
                [_zero_total(scopes[key])],
                band=bands.rules(scopes[key]),
                as_of=as_of,
                period_offset=command.period_offset,
                first_activity=None,
                with_orders=with_orders,
            )
            for key in _scopes_absent_from(rows, scopes)
        ]
        charted: list[TrackingRow] = []
        for row in [*rows, *extras]:
            span = shared or resolve_chart_span(
                today=as_of.astimezone(_site_zone(row.scope.site_timezone)).date(),
                window_unit=command.chart_unit,
                count=command.chart_count,
                start=None,
                end=None,
                bucket=command.chart_bucket,
            )
            points = _chart_points(
                by_scope.get(row.scope.key, {}), span, window=row.band.window, with_orders=with_orders
            )
            charted.append(replace(row, chart=points))
        return charted, query_unit

    @staticmethod
    def _evaluate(  # pylint: disable=too-many-arguments,too-many-locals
        scope_totals: list[TrackingPeriodTotal],
        *,
        band: BandRules,
        as_of: datetime,
        period_offset: int,
        first_activity: date | None,
        with_orders: bool,
        keep_history: bool = True,
    ) -> TrackingRow:
        window = band.window
        scope = scope_totals[0].scope
        by_period = {total.period_start: total for total in scope_totals}
        local_today = as_of.astimezone(_site_zone(scope.site_timezone)).date()
        current_start = shift_period(
            period_start(local_today, window.granularity),
            window.granularity,
            -period_offset,
        )
        first_period = period_start(first_activity, window.granularity) if first_activity else current_start
        history_starts = tuple(
            start
            for start in lookback_period_starts(current_start, window.granularity, window.lookback_periods)
            if start >= first_period
        )
        current = by_period.get(current_start)
        period_complete = period_offset > 0

        def metric(pick: str) -> TrackedMetric:
            quantities = [getattr(by_period[start], pick) if start in by_period else _ZERO for start in history_starts]
            return TrackedMetric(
                evaluation=evaluate_metric(
                    current=getattr(current, pick) if current is not None else _ZERO,
                    history=quantities,
                    window=window,
                    period_complete=period_complete,
                ),
                history=tuple(
                    PeriodQuantity(period_start=start, quantity=quantity)
                    for start, quantity in zip(history_starts, quantities, strict=True)
                )
                if keep_history
                else (),
            )

        def ratio_metric() -> TrackedMetric | None:
            current_ratio = (
                compute_consume_purchase_ratio(
                    consumed_weight=current.consumed,
                    received_weight=current.received,
                )
                if current is not None
                else None
            )
            if current_ratio is None:
                return None
            ratio_points: list[PeriodQuantity] = []
            for start in history_starts:
                past = by_period.get(start)
                if past is None:
                    continue
                past_ratio = compute_consume_purchase_ratio(
                    consumed_weight=past.consumed,
                    received_weight=past.received,
                )
                if past_ratio is not None:
                    ratio_points.append(PeriodQuantity(period_start=start, quantity=past_ratio))
            return TrackedMetric(
                evaluation=evaluate_metric(
                    current=current_ratio,
                    history=[point.quantity for point in ratio_points],
                    window=window,
                    period_complete=period_complete,
                ),
                history=tuple(ratio_points) if keep_history else (),
            )

        return TrackingRow(
            scope=scope,
            period_start=current_start,
            period_end=shift_period(current_start, window.granularity, 1),
            period_complete=period_complete,
            ordered=metric("ordered") if with_orders else None,
            consumed=metric("consumed"),
            received=metric("received"),
            ratio=ratio_metric(),
            received_from_suppliers=current.received_from_suppliers if current is not None else _ZERO,
            received_from_transfers=current.received_from_transfers if current is not None else _ZERO,
            band=band,
        )
