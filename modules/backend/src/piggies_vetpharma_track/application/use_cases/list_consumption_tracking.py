"""Purchase-order, receiving, and consumption tracker: rolling-baseline alerts per item and site."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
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

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class ListConsumptionTrackingCommand:
    """``period_offset`` 0 = current (in progress), 1 = last complete period."""

    period_offset: int = 0
    site_id: UUID | None = None
    item_id: UUID | None = None
    alerts_only: bool = False
    limit: int = 500
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class PeriodQuantity:
    """Quantity in one historical period."""

    period_start: date
    quantity: Decimal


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

    @property
    def has_alert(self) -> bool:
        """True when any metric is outside its band."""
        return any(
            metric.evaluation.status in TRACKING_ALERT_STATUSES
            for metric in (self.ordered, self.received, self.consumed)
        )


@dataclass(frozen=True, slots=True)
class ListConsumptionTrackingResult:
    """Rows plus the effective tenant window."""

    window: TrackingWindow
    items: tuple[TrackingRow, ...]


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
        if command.alerts_only:
            rows = [row for row in rows if row.has_alert]
        rows.sort(key=lambda row: (not row.has_alert, row.scope.item_code, row.scope.site_code))
        return ListConsumptionTrackingResult(window=window, items=tuple(rows[: command.limit]))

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
