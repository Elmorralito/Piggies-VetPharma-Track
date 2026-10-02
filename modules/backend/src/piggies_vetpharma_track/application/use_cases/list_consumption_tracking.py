"""Purchase-order, receiving, and consumption tracker: rolling-baseline alerts per item and site."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from piggies_vetpharma_track.application.ports.consumption_tracking import (
    ConsumptionTrackingQuery,
    TrackingPeriodTotal,
    TrackingScope,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.domain.consumption_tracking import (
    TRACKING_ALERT_STATUSES,
    MetricEvaluation,
    TrackingWindow,
    evaluate_metric,
    lookback_period_starts,
    period_start,
    shift_period,
)
from piggies_vetpharma_track.domain.consumption_tracking.band import compute_band
from piggies_vetpharma_track.domain.consumption_tracking.span import DisplaySpan, resolve_chart_span

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class ListConsumptionTrackingCommand:  # pylint: disable=too-many-instance-attributes
    """``period_offset`` 0 = current (in progress), 1 = last complete period.

    Chart span is independent of the alert lookback: a preset (``chart_count`` of
    ``chart_unit``) or an inclusive ``chart_from``/``chart_to`` range.
    ``chart_bucket`` may be finer than the window (e.g. weekly points across 6 months).
    """

    period_offset: int = 0
    site_id: UUID | None = None
    item_id: UUID | None = None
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
class ChartPoint:
    """One bucket of the chart window, with optional rolling bands per metric."""

    period_start: date
    ordered: Decimal
    received: Decimal
    consumed: Decimal
    ordered_band: ChartMetricBand = ChartMetricBand()
    received_band: ChartMetricBand = ChartMetricBand()
    consumed_band: ChartMetricBand = ChartMetricBand()


@dataclass(frozen=True, slots=True)
class TrackedMetric:
    """Evaluated metric plus the history that fed its baseline."""

    evaluation: MetricEvaluation
    history: tuple[PeriodQuantity, ...]


@dataclass(frozen=True, slots=True)
class TrackingRow:  # pylint: disable=too-many-instance-attributes
    """Ordered, received, and consumed evaluation for one item at one site."""

    scope: TrackingScope
    period_start: date
    period_end: date
    period_complete: bool
    ordered: TrackedMetric
    consumed: TrackedMetric
    received: TrackedMetric
    received_from_suppliers: Decimal
    received_from_transfers: Decimal
    chart: tuple[ChartPoint, ...] = ()

    @property
    def has_alert(self) -> bool:
        """True when any metric is outside its band."""
        return any(
            metric.evaluation.status in TRACKING_ALERT_STATUSES
            for metric in (self.ordered, self.received, self.consumed)
        )


@dataclass(frozen=True, slots=True)
class ListConsumptionTrackingResult:
    """Rows plus the effective tenant window and the chart span, when one was requested."""

    window: TrackingWindow
    items: tuple[TrackingRow, ...]
    chart_unit: str | None = None
    chart_from: date | None = None
    chart_to: date | None = None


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
) -> tuple[ChartPoint, ...]:
    """Visible buckets plus a trailing rolling band using the tenant lookback."""
    lookback = window.lookback_periods
    preamble = tuple(shift_period(span.first, span.unit, -offset) for offset in range(lookback, 0, -1))
    timeline = (*preamble, *span.starts)
    ordered_hist: list[Decimal] = []
    received_hist: list[Decimal] = []
    consumed_hist: list[Decimal] = []
    points: list[ChartPoint] = []
    visible = set(span.starts)
    for start in timeline:
        total = totals.get(start)
        ordered = total.ordered if total is not None else _ZERO
        received = total.received if total is not None else _ZERO
        consumed = total.consumed if total is not None else _ZERO
        ordered_band = _metric_band(ordered_hist, lookback=lookback, window=window)
        received_band = _metric_band(received_hist, lookback=lookback, window=window)
        consumed_band = _metric_band(consumed_hist, lookback=lookback, window=window)
        if start in visible:
            points.append(
                ChartPoint(
                    period_start=start,
                    ordered=ordered,
                    received=received,
                    consumed=consumed,
                    ordered_band=ordered_band,
                    received_band=received_band,
                    consumed_band=consumed_band,
                )
            )
        ordered_hist.append(ordered)
        received_hist.append(received)
        consumed_hist.append(consumed)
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
    known = {(row.scope.item_id, row.scope.site_id) for row in rows}
    return [key for key in scopes if key not in known]


def _index_chart_totals(
    rows: list[TrackingRow],
    totals: list[TrackingPeriodTotal] | tuple[TrackingPeriodTotal, ...],
) -> tuple[dict[tuple[UUID, UUID], dict[date, TrackingPeriodTotal]], dict[tuple[UUID, UUID], TrackingScope]]:
    by_scope: dict[tuple[UUID, UUID], dict[date, TrackingPeriodTotal]] = defaultdict(dict)
    scopes = {(row.scope.item_id, row.scope.site_id): row.scope for row in rows}
    for total in totals:
        key = (total.scope.item_id, total.scope.site_id)
        by_scope[key][total.period_start] = total
        scopes.setdefault(key, total.scope)
    return by_scope, scopes


def _with_chart(
    row: TrackingRow,
    *,
    command: ListConsumptionTrackingCommand,
    as_of: datetime,
    shared: DisplaySpan | None,
    by_scope: dict[tuple[UUID, UUID], dict[date, TrackingPeriodTotal]],
    window: TrackingWindow,
) -> TrackingRow:
    if shared is not None:
        span = shared
    else:
        local_today = as_of.astimezone(_site_zone(row.scope.site_timezone)).date()
        span = resolve_chart_span(
            today=local_today,
            window_unit=command.chart_unit,
            count=command.chart_count,
            start=None,
            end=None,
            bucket=command.chart_bucket,
        )
    points = _chart_points(
        by_scope.get((row.scope.item_id, row.scope.site_id), {}),
        span,
        window=window,
    )
    return replace(row, chart=points)


def _site_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        return ZoneInfo("UTC")


class ListConsumptionTrackingHandler:
    """Derive rolling baselines from ledger history at read time (nothing is stored)."""

    def __init__(
        self,
        *,
        query: ConsumptionTrackingQuery,
        settings: TenantSettingsRepository,
    ) -> None:
        self._query = query
        self._settings = settings

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ListConsumptionTrackingCommand,
    ) -> ListConsumptionTrackingResult:
        """function handle."""
        policy = self._settings.get(tenant_id=tenant_id)
        window = TrackingWindow(
            granularity=policy.tracking_granularity,
            lookback_periods=policy.tracking_lookback_periods,
            tolerance_mode=policy.tracking_tolerance_mode,
            tolerance_value=policy.tracking_tolerance_value,
        )
        as_of = command.as_of or datetime.now(tz=UTC)
        # Site-local dates sit within ±1 day of UTC, so start one day early to cover every zone.
        earliest_start = shift_period(
            period_start(as_of.date() - timedelta(days=1), window.granularity),
            window.granularity,
            -(window.lookback_periods + command.period_offset),
        )
        totals = self._query.period_totals(
            tenant_id=tenant_id,
            granularity=window.granularity,
            since=datetime.combine(earliest_start - timedelta(days=1), datetime.min.time(), tzinfo=UTC),
            until=as_of,
            site_id=command.site_id,
            item_id=command.item_id,
        )
        first_activity = self._query.first_activity_dates(
            tenant_id=tenant_id,
            site_id=command.site_id,
            item_id=command.item_id,
        )

        grouped: dict[tuple[UUID, UUID], list[TrackingPeriodTotal]] = defaultdict(list)
        for total in totals:
            grouped[(total.scope.item_id, total.scope.site_id)].append(total)

        rows = [
            self._evaluate(
                scope_totals,
                window=window,
                as_of=as_of,
                period_offset=command.period_offset,
                first_activity=first_activity.get(key),
            )
            for key, scope_totals in grouped.items()
        ]
        chart_unit: str | None = None
        chart_from: date | None = None
        chart_to: date | None = None
        if _wants_chart(command):
            rows, chart_unit = self._attach_chart(
                rows,
                tenant_id=tenant_id,
                command=command,
                as_of=as_of,
                window=window,
            )
            if rows and rows[0].chart:
                chart_from = rows[0].chart[0].period_start
                chart_to = rows[0].chart[-1].period_start
        if command.alerts_only:
            rows = [row for row in rows if row.has_alert]
        rows.sort(key=lambda row: (not row.has_alert, row.scope.item_code, row.scope.site_code))
        return ListConsumptionTrackingResult(
            window=window,
            items=tuple(rows[: command.limit]),
            chart_unit=chart_unit,
            chart_from=chart_from,
            chart_to=chart_to,
        )

    def _attach_chart(  # pylint: disable=too-many-locals
        self,
        rows: list[TrackingRow],
        *,
        tenant_id: UUID,
        command: ListConsumptionTrackingCommand,
        as_of: datetime,
        window: TrackingWindow,
    ) -> tuple[list[TrackingRow], str]:
        """Fill each row's chart buckets. Returns rows and the bucket unit actually used."""
        probe, query_unit = _resolve_span_for_sites(command, as_of, rows)
        shared = probe if command.chart_from is not None else None
        # Pull lookback buckets before the window so the first visible points get a band.
        first = shift_period(probe.first, query_unit, -window.lookback_periods)
        until = datetime.combine(
            shift_period(probe.last, query_unit, 1) + timedelta(days=1),
            datetime.min.time(),
            tzinfo=UTC,
        )
        totals = self._query.period_totals(
            tenant_id=tenant_id,
            granularity=query_unit,
            since=datetime.combine(first - timedelta(days=1), datetime.min.time(), tzinfo=UTC),
            until=max(as_of, until),
            site_id=command.site_id,
            item_id=command.item_id,
        )
        by_scope, scopes = _index_chart_totals(rows, totals)
        extras = [
            self._evaluate(
                [_zero_total(scopes[key])],
                window=window,
                as_of=as_of,
                period_offset=command.period_offset,
                first_activity=None,
            )
            for key in _scopes_absent_from(rows, scopes)
        ]
        charted = [
            _with_chart(
                row,
                command=command,
                as_of=as_of,
                shared=shared,
                by_scope=by_scope,
                window=window,
            )
            for row in [*rows, *extras]
        ]
        return charted, query_unit

    @staticmethod
    def _evaluate(
        scope_totals: list[TrackingPeriodTotal],
        *,
        window: TrackingWindow,
        as_of: datetime,
        period_offset: int,
        first_activity: date | None,
    ) -> TrackingRow:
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
            history = tuple(
                PeriodQuantity(
                    period_start=start,
                    quantity=getattr(by_period[start], pick) if start in by_period else _ZERO,
                )
                for start in history_starts
            )
            return TrackedMetric(
                evaluation=evaluate_metric(
                    current=getattr(current, pick) if current is not None else _ZERO,
                    history=[entry.quantity for entry in history],
                    window=window,
                    period_complete=period_complete,
                ),
                history=history,
            )

        return TrackingRow(
            scope=scope,
            period_start=current_start,
            period_end=shift_period(current_start, window.granularity, 1),
            period_complete=period_complete,
            ordered=metric("ordered"),
            consumed=metric("consumed"),
            received=metric("received"),
            received_from_suppliers=current.received_from_suppliers if current is not None else _ZERO,
            received_from_transfers=current.received_from_transfers if current is not None else _ZERO,
        )
