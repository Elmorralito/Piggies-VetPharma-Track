"""Tracker use case over an in-memory ledger aggregate (no database)."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from piggies_vetpharma_track.application.ports.consumption_tracking import (
    TrackingPeriodTotal,
    TrackingScope,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettings
from piggies_vetpharma_track.application.use_cases.list_consumption_tracking import (
    ListConsumptionTrackingCommand,
    ListConsumptionTrackingHandler,
)
from piggies_vetpharma_track.domain.consumption_tracking import (
    TRACKING_STATUS_ABOVE,
    TRACKING_STATUS_BELOW,
    TRACKING_STATUS_INSUFFICIENT_HISTORY,
    TRACKING_STATUS_WITHIN,
)

TENANT_ID = uuid.uuid4()
AS_OF = datetime(2026, 9, 28, 12, tzinfo=UTC)


def _settings(**overrides: object) -> TenantSettings:
    base = TenantSettings(
        tenant_id=TENANT_ID,
        allow_access_requests=True,
        pen_bin_hierarchy_enabled=False,
        compliance_module_enabled=True,
        replenishment_module_enabled=True,
        transfers_module_enabled=True,
        ledger_module_enabled=True,
        feed_mill_module_enabled=True,
        consume_module_enabled=True,
        procurement_requests_enabled=True,
        procurement_orders_enabled=True,
        procurement_receive_enabled=True,
        fefo_consume_enabled=True,
        count_variance_tolerance=Decimal(0),
        count_approver_threshold=None,
        count_stale_days=7,
        tracking_granularity="month",
        tracking_lookback_periods=3,
        tracking_tolerance_mode="percent",
        tracking_tolerance_value=Decimal(25),
        default_locale="en_US",
        session_idle_timeout_minutes=30,
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


class _FakeSettings:
    def __init__(self, settings: TenantSettings) -> None:
        self._settings = settings

    def get(self, *, tenant_id: uuid.UUID) -> TenantSettings:
        del tenant_id
        return self._settings


class _FakeQuery:
    def __init__(self, totals: list[TrackingPeriodTotal], first: dict[tuple[uuid.UUID, uuid.UUID], date]) -> None:
        self._totals = tuple(totals)
        self._first = first

    def period_totals(self, **_: object) -> tuple[TrackingPeriodTotal, ...]:
        return self._totals

    def first_activity_dates(self, **_: object) -> dict[tuple[uuid.UUID, uuid.UUID], date]:
        return self._first


def _scope(code: str, timezone: str = "UTC") -> TrackingScope:
    return TrackingScope(
        item_id=uuid.uuid4(),
        item_code=code,
        item_name=code,
        quantity_uom="kg",
        site_id=uuid.uuid4(),
        site_code="S1",
        site_name="Site",
        site_timezone=timezone,
    )


def _total(  # pylint: disable=too-many-arguments
    scope: TrackingScope, start: date, consumed: int, received: int = 0, transferred: int = 0, ordered: int = 0
) -> TrackingPeriodTotal:
    return TrackingPeriodTotal(
        scope=scope,
        period_start=start,
        ordered=Decimal(ordered),
        consumed=Decimal(consumed),
        received_from_suppliers=Decimal(received),
        received_from_transfers=Decimal(transferred),
    )


def _handler(
    totals: list[TrackingPeriodTotal],
    first: dict[tuple[uuid.UUID, uuid.UUID], date],
    **settings: object,
) -> ListConsumptionTrackingHandler:
    return ListConsumptionTrackingHandler(
        query=_FakeQuery(totals, first),
        settings=_FakeSettings(_settings(**settings)),  # type: ignore[arg-type]
    )


def test_current_period_flags_above_but_not_below() -> None:
    hot = _scope("HOT")
    cold = _scope("COLD")
    totals = [
        *(_total(hot, date(2026, month, 1), 100, received=100, ordered=100) for month in (6, 7, 8)),
        _total(hot, date(2026, 9, 1), 200, received=60, transferred=30, ordered=500),
        *(_total(cold, date(2026, month, 1), 100) for month in (6, 7, 8)),
        _total(cold, date(2026, 9, 1), 5),
    ]
    first = {(s.item_id, s.site_id): date(2026, 1, 1) for s in (hot, cold)}
    result = _handler(totals, first).handle(
        tenant_id=TENANT_ID,
        command=ListConsumptionTrackingCommand(as_of=AS_OF),
    )
    rows = {row.scope.item_code: row for row in result.items}
    assert rows["HOT"].period_start == date(2026, 9, 1)
    assert rows["HOT"].period_end == date(2026, 10, 1)
    assert rows["HOT"].period_complete is False
    assert rows["HOT"].consumed.evaluation.status == TRACKING_STATUS_ABOVE
    assert rows["HOT"].received.evaluation.status == TRACKING_STATUS_WITHIN
    assert rows["HOT"].received.evaluation.current == Decimal(90)
    assert rows["HOT"].received_from_suppliers == Decimal(60)
    assert rows["HOT"].received_from_transfers == Decimal(30)
    assert rows["HOT"].ordered.evaluation.status == TRACKING_STATUS_ABOVE
    band = rows["HOT"].ordered.evaluation.band
    assert band is not None and band.baseline == Decimal(100)
    assert rows["COLD"].consumed.evaluation.status == TRACKING_STATUS_WITHIN
    assert result.items[0].scope.item_code == "HOT"


def test_previous_period_flags_below_and_alerts_only_filters() -> None:
    low = _scope("LOW")
    steady = _scope("STEADY")
    totals = [
        *(_total(low, date(2026, month, 1), 100) for month in (5, 6, 7)),
        _total(low, date(2026, 8, 1), 10),
        *(_total(steady, date(2026, month, 1), 100) for month in (5, 6, 7, 8)),
    ]
    first = {(s.item_id, s.site_id): date(2026, 1, 1) for s in (low, steady)}
    result = _handler(totals, first).handle(
        tenant_id=TENANT_ID,
        command=ListConsumptionTrackingCommand(period_offset=1, alerts_only=True, as_of=AS_OF),
    )
    assert [row.scope.item_code for row in result.items] == ["LOW"]
    row = result.items[0]
    assert row.period_start == date(2026, 8, 1)
    assert row.period_complete is True
    assert row.consumed.evaluation.status == TRACKING_STATUS_BELOW
    assert [point.period_start for point in row.consumed.history] == [
        date(2026, 5, 1),
        date(2026, 6, 1),
        date(2026, 7, 1),
    ]


def test_missing_periods_count_as_zero_and_new_items_lack_history() -> None:
    sparse = _scope("SPARSE")
    fresh = _scope("FRESH")
    totals = [
        _total(sparse, date(2026, 6, 1), 30),
        _total(sparse, date(2026, 9, 1), 5),
        _total(fresh, date(2026, 8, 1), 40),
        _total(fresh, date(2026, 9, 1), 40),
    ]
    first = {
        (sparse.item_id, sparse.site_id): date(2026, 6, 10),
        (fresh.item_id, fresh.site_id): date(2026, 8, 3),
    }
    result = _handler(totals, first).handle(
        tenant_id=TENANT_ID,
        command=ListConsumptionTrackingCommand(as_of=AS_OF),
    )
    rows = {row.scope.item_code: row for row in result.items}
    sparse_band = rows["SPARSE"].consumed.evaluation.band
    assert sparse_band is not None
    assert sparse_band.baseline == Decimal(10)
    assert rows["FRESH"].consumed.evaluation.status == TRACKING_STATUS_INSUFFICIENT_HISTORY


def test_weekly_buckets_follow_site_timezone() -> None:
    # 2026-09-28 02:00 UTC is still Sunday 2026-09-27 in Bogotá (UTC-5).
    scope = _scope("TZ", timezone="America/Bogota")
    as_of = datetime(2026, 9, 28, 2, tzinfo=UTC)
    totals = [_total(scope, date(2026, 9, day), 10) for day in (7, 14, 21)]
    first = {(scope.item_id, scope.site_id): date(2026, 1, 1)}
    result = _handler(totals, first, tracking_granularity="week").handle(
        tenant_id=TENANT_ID,
        command=ListConsumptionTrackingCommand(as_of=as_of),
    )
    row = result.items[0]
    assert row.period_start == date(2026, 9, 21)
    assert [point.period_start for point in row.consumed.history] == [
        date(2026, 8, 31),
        date(2026, 9, 7),
        date(2026, 9, 14),
    ]


def test_chart_preset_uses_its_own_buckets_and_keeps_the_alert_band() -> None:
    scope = _scope("HOT")
    months = [
        *(_total(scope, date(2026, month, 1), 10) for month in (6, 7, 8)),
        _total(scope, date(2026, 9, 1), 40),
    ]
    days = [
        _total(scope, date(2026, 9, 26), 1),
        _total(scope, date(2026, 9, 27), 2),
        _total(scope, date(2026, 9, 28), 4),
    ]

    class _SplitQuery(_FakeQuery):
        def period_totals(self, *, granularity: str, **_: object) -> tuple[TrackingPeriodTotal, ...]:
            return tuple(days if granularity == "day" else months)

    handler = ListConsumptionTrackingHandler(
        query=_SplitQuery(months, {(scope.item_id, scope.site_id): date(2026, 6, 1)}),
        settings=_FakeSettings(_settings()),
    )
    result = handler.handle(
        tenant_id=TENANT_ID,
        command=ListConsumptionTrackingCommand(as_of=AS_OF, chart_unit="day", chart_count=3),
    )
    row = result.items[0]
    assert result.chart_unit == "day"
    assert [point.period_start for point in row.chart] == [
        date(2026, 9, 26),
        date(2026, 9, 27),
        date(2026, 9, 28),
    ]
    assert [point.consumed for point in row.chart] == [Decimal(1), Decimal(2), Decimal(4)]
    assert row.consumed.evaluation.current == Decimal(40)
    assert row.consumed.evaluation.status == TRACKING_STATUS_ABOVE


def test_chart_bucket_finer_than_window_and_carries_rolling_bands() -> None:
    scope = _scope("HOT")
    months = [
        *(_total(scope, date(2026, month, 1), 10) for month in (6, 7, 8)),
        _total(scope, date(2026, 9, 1), 40),
    ]
    weeks = [
        _total(scope, date(2026, 8, 3), 8),
        _total(scope, date(2026, 8, 10), 9),
        _total(scope, date(2026, 8, 17), 10),
        _total(scope, date(2026, 8, 24), 11),
        _total(scope, date(2026, 8, 31), 12),
        _total(scope, date(2026, 9, 7), 13),
        _total(scope, date(2026, 9, 14), 14),
        _total(scope, date(2026, 9, 21), 15),
        _total(scope, date(2026, 9, 28), 50),
    ]

    class _SplitQuery(_FakeQuery):
        def period_totals(self, *, granularity: str, **_: object) -> tuple[TrackingPeriodTotal, ...]:
            return tuple(weeks if granularity == "week" else months)

    handler = ListConsumptionTrackingHandler(
        query=_SplitQuery(months, {(scope.item_id, scope.site_id): date(2026, 6, 1)}),
        settings=_FakeSettings(_settings()),
    )
    result = handler.handle(
        tenant_id=TENANT_ID,
        command=ListConsumptionTrackingCommand(
            as_of=AS_OF,
            chart_unit="month",
            chart_count=3,
            chart_bucket="week",
        ),
    )
    row = result.items[0]
    assert result.chart_unit == "week"
    assert len(row.chart) >= 6
    last = row.chart[-1]
    assert last.consumed == Decimal(50)
    assert last.consumed_band.baseline is not None
    assert last.consumed_band.upper is not None
    assert last.consumed > last.consumed_band.upper
