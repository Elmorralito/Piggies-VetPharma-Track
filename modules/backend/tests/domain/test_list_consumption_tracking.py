"""Tracker use case over an in-memory ledger aggregate (no database)."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from piggies_vetpharma_track.application.ports.consumption_tracking import (
    TrackingPeriodTotal,
    TrackingScope,
)
from piggies_vetpharma_track.application.ports.insights_config import StoredUserScope
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettings
from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccessResolver
from piggies_vetpharma_track.application.use_cases.list_consumption_tracking import (
    ListConsumptionTrackingCommand,
    ListConsumptionTrackingHandler,
)
from piggies_vetpharma_track.domain.configuration import SettingOverride
from piggies_vetpharma_track.domain.consumption_tracking import (
    TRACKING_STATUS_ABOVE,
    TRACKING_STATUS_BELOW,
    TRACKING_STATUS_INSUFFICIENT_HISTORY,
    TRACKING_STATUS_WITHIN,
)
from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DIRECTOR,
    ROLE_DISPATCH,
    ROLE_TENANT_ADMIN,
    ROLE_VETERINARIAN,
)
from piggies_vetpharma_track.domain.insights import (
    SCOPE_MODE_RESTRICTED,
    SCOPE_MODE_TENANT,
    FactFilter,
    ScopeRule,
)

TENANT_ID = uuid.uuid4()
USER_ID = uuid.uuid4()
SITE_A = uuid.uuid4()
SITE_B = uuid.uuid4()
ADMIN_GRANTS = (SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=SITE_A),)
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


class _FakeGrants:
    """Live grants for the caller; only the two reads the tracker uses."""

    def __init__(
        self,
        grants: tuple[SiteRoleGrant, ...] = ADMIN_GRANTS,
        stored: dict[str, frozenset[str]] | None = None,
    ) -> None:
        self._grants = grants
        self._stored = stored or {}

    def list_for_user(self, *, tenant_id: uuid.UUID, user_id: uuid.UUID) -> tuple[SiteRoleGrant, ...]:
        del tenant_id, user_id
        return self._grants

    def stored_permissions(self, *, tenant_id: uuid.UUID) -> dict[str, frozenset[str]]:
        del tenant_id
        return self._stored


class _FakeConfig:
    """Stored scope and setting overrides, as the Insights reads see them."""

    def __init__(
        self,
        scope: StoredUserScope | None = None,
        overrides: tuple[SettingOverride, ...] = (),
        barn_sites: dict[uuid.UUID, uuid.UUID] | None = None,
    ) -> None:
        self._scope = scope or StoredUserScope()
        self._overrides = overrides
        self._barn_sites = barn_sites or {}

    def user_scope(self, *, tenant_id: uuid.UUID, user_id: uuid.UUID) -> StoredUserScope:
        del tenant_id, user_id
        return self._scope

    def barn_sites(self, *, tenant_id: uuid.UUID, barn_ids: object) -> dict[uuid.UUID, uuid.UUID]:
        del tenant_id, barn_ids
        return self._barn_sites

    def overrides(self, *, tenant_id: uuid.UUID) -> tuple[SettingOverride, ...]:
        del tenant_id
        return self._overrides

    def tenant_values(self, *, tenant_id: uuid.UUID) -> dict[str, object]:
        del tenant_id
        return {}


class _FakeQuery:
    def __init__(self, totals: list[TrackingPeriodTotal], first: dict[tuple[uuid.UUID, uuid.UUID], date]) -> None:
        self._totals = tuple(totals)
        self._first = first
        self.calls: list[dict[str, object]] = []
        self.drafts = 0

    def period_totals(self, **kwargs: object) -> tuple[TrackingPeriodTotal, ...]:
        self.calls.append(kwargs)
        return self._totals

    def first_activity_dates(self, **kwargs: object) -> dict[tuple[uuid.UUID, uuid.UUID], date]:
        self.calls.append(kwargs)
        return self._first

    def on_hand_by_place(self, **_: object) -> dict[tuple[uuid.UUID, uuid.UUID], Decimal]:
        return {}

    def pending_drafts(self, **_: object) -> int:
        return self.drafts


def _build(
    query: _FakeQuery,
    settings: TenantSettings | None = None,
    grants: _FakeGrants | None = None,
    config: _FakeConfig | None = None,
) -> ListConsumptionTrackingHandler:
    access = InsightsAccessResolver(
        grants=grants or _FakeGrants(),  # type: ignore[arg-type]
        config=config or _FakeConfig(),  # type: ignore[arg-type]
        tenant_settings=_FakeSettings(settings or _settings()),  # type: ignore[arg-type]
    )
    return ListConsumptionTrackingHandler(query=query, access=access)  # type: ignore[arg-type]


def _scope(code: str, timezone: str = "UTC", item_class: str = "feed") -> TrackingScope:
    return TrackingScope(
        item_id=uuid.uuid4(),
        item_code=code,
        item_name=code,
        item_class=item_class,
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
    return _build(_FakeQuery(totals, first), _settings(**settings))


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
        user_id=USER_ID,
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
        user_id=USER_ID,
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
        user_id=USER_ID,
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
        user_id=USER_ID,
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

    handler = _build(_SplitQuery(months, {(scope.item_id, scope.site_id): date(2026, 6, 1)}))
    result = handler.handle(
        tenant_id=TENANT_ID,
        user_id=USER_ID,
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

    handler = _build(_SplitQuery(months, {(scope.item_id, scope.site_id): date(2026, 6, 1)}))
    result = handler.handle(
        tenant_id=TENANT_ID,
        user_id=USER_ID,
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


def _scoped_handler(
    grants: tuple[SiteRoleGrant, ...],
    stored: dict[str, frozenset[str]] | None = None,
) -> tuple[ListConsumptionTrackingHandler, _FakeQuery]:
    query = _FakeQuery([], {})
    return _build(query, grants=_FakeGrants(grants, stored)), query


def _site_ids(query: _FakeQuery) -> set[object]:
    return {call["scope"].site_ids for call in query.calls}  # type: ignore[attr-defined]


def _read(handler: ListConsumptionTrackingHandler, **command: object) -> object:
    return handler.handle(
        tenant_id=TENANT_ID,
        user_id=USER_ID,
        command=ListConsumptionTrackingCommand(as_of=AS_OF, **command),  # type: ignore[arg-type]
    )


def test_each_role_reads_only_the_sites_its_grants_reach() -> None:
    manager = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)
    approver = (SiteRoleGrant(role_code=ROLE_APPROVER, site_id=SITE_A),)
    both = (*manager, SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_B))
    director = (SiteRoleGrant(role_code=ROLE_DIRECTOR, site_id=SITE_B),)
    auditor = (SiteRoleGrant(role_code="auditor", site_id=SITE_A),)
    cases: list[tuple[str, tuple[SiteRoleGrant, ...], dict[str, frozenset[str]] | None, dict[str, object], object]] = [
        ("site manager", manager, None, {}, {(SITE_A,)}),
        ("single-site approver", approver, None, {}, {(SITE_A,)}),
        ("tenant admin", ADMIN_GRANTS, None, {}, {None}),
        ("a requested site narrows", both, None, {"site_id": SITE_B}, {(SITE_B,)}),
        ("director, by permission", director, None, {}, {(SITE_B,)}),
        ("custom role with insights.view", auditor, {"auditor": frozenset({"insights.view"})}, {}, {(SITE_A,)}),
    ]
    wrong = []
    for label, grants, stored, command, expected in cases:
        handler, query = _scoped_handler(grants, stored)
        _read(handler, **command)
        if not query.calls or _site_ids(query) != expected:
            wrong.append((label, _site_ids(query)))
    assert wrong == []


def test_a_caller_without_access_reads_nothing_and_never_queries() -> None:
    for role in (ROLE_DISPATCH, ROLE_APPROVER):  # Balance roles refuse out-of-horizon filters
        handler, query = _scoped_handler((SiteRoleGrant(role_code=role, site_id=SITE_A),))
        with pytest.raises(AuthorizationError):
            _read(handler, site_id=SITE_B)
        assert not query.calls

    for label, grants in (
        ("no balance access", (SiteRoleGrant(role_code=ROLE_VETERINARIAN, site_id=SITE_A),)),
        ("no grants at all", ()),
    ):
        handler, query = _scoped_handler(grants)
        assert _read(handler).items == (), label  # type: ignore[attr-defined]
        assert not query.calls, label

    handler, _ = _scoped_handler(ADMIN_GRANTS)
    with pytest.raises(ValueError, match="grain"):
        _read(handler, grain="pen")


def test_stored_scope_and_requested_filters_reach_the_query_like_insights() -> None:
    query = _FakeQuery([], {})
    restricted = _build(
        query,
        grants=_FakeGrants((SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)),
        config=_FakeConfig(
            StoredUserScope(
                mode=SCOPE_MODE_RESTRICTED,
                rules=(ScopeRule(dimension="item_class", value="medical"),),
            )
        ),
    )
    _read(restricted)
    assert {call["scope"] for call in query.calls} == {FactFilter(site_ids=(SITE_A,), item_classes=("medical",))}

    query = _FakeQuery([], {})
    tenant_mode = _build(
        query,
        grants=_FakeGrants((SiteRoleGrant(role_code=ROLE_DIRECTOR, site_id=SITE_A),)),
        config=_FakeConfig(StoredUserScope(mode=SCOPE_MODE_TENANT)),
    )
    result = _read(tenant_mode)
    assert _site_ids(query) == {None}  # no site grants needed
    assert result.scope.mode == SCOPE_MODE_TENANT  # type: ignore[attr-defined]

    barn, item = uuid.uuid4(), uuid.uuid4()
    handler, query = _scoped_handler(ADMIN_GRANTS)
    _read(handler, barn_id=barn, item_id=item)
    assert {call["scope"] for call in query.calls} == {FactFilter(barn_ids=(barn,), item_ids=(item,))}


def _steady_then(scope: TrackingScope, last: int) -> list[TrackingPeriodTotal]:
    return [
        *(_total(scope, date(2026, month, 1), 100, received=100, ordered=100) for month in (6, 7, 8)),
        _total(scope, date(2026, 9, 1), last, received=100, ordered=100),
    ]


def test_band_overrides_and_silencing_shape_only_the_rows_they_name() -> None:
    wide, plain = _scope("WIDE"), _scope("PLAIN")
    handler = _build(
        _FakeQuery(
            [*_steady_then(wide, 140), *_steady_then(plain, 140)], {s.key: date(2026, 1, 1) for s in (wide, plain)}
        ),
        config=_FakeConfig(
            overrides=(
                SettingOverride(
                    key="tracking_tolerance_value", level="item", subject=str(wide.item_id), value=Decimal(50)
                ),
            )
        ),
    )
    rows = {row.scope.item_code: row for row in _read(handler).items}  # type: ignore[attr-defined]
    assert rows["WIDE"].consumed.evaluation.status == TRACKING_STATUS_WITHIN
    assert rows["PLAIN"].consumed.evaluation.status == TRACKING_STATUS_ABOVE
    assert dict(rows["WIDE"].band.levels)["tracking_tolerance_value"] == "item"
    assert dict(rows["PLAIN"].band.levels)["tracking_tolerance_value"] == "tenant"
    assert rows["WIDE"].band.window.tolerance_value == Decimal(50)

    medical = _scope("MED", item_class="medical")
    query = _FakeQuery(_steady_then(medical, 100), {medical.key: date(2026, 1, 1)})
    handler = _build(
        query,
        config=_FakeConfig(
            overrides=(
                SettingOverride(key="tracking_lookback_periods", level="item_class", subject="medical", value=6),
            )
        ),
    )
    row = _read(handler).items[0]  # type: ignore[attr-defined]
    assert (row.band.window.lookback_periods, len(row.consumed.history)) == (6, 6)
    since = next(call["since"] for call in query.calls if "since" in call)
    assert since < datetime(2026, 3, 1, tzinfo=UTC)  # type: ignore[operator]  # the history read reaches back further

    hot = _scope("HOT")
    handler = _build(
        _FakeQuery(_steady_then(hot, 500), {hot.key: date(2026, 1, 1)}),
        config=_FakeConfig(
            overrides=(
                SettingOverride(
                    key="tracking_metrics_alerting",
                    level="item",
                    subject=str(hot.item_id),
                    value=["ordered", "received"],
                ),
            )
        ),
    )
    row = _read(handler).items[0]  # type: ignore[attr-defined]
    assert row.consumed.evaluation.status == TRACKING_STATUS_ABOVE  # still evaluated
    assert row.has_alert is False  # but never alerts
    assert _read(handler, alerts_only=True).items == ()  # type: ignore[attr-defined]


def test_barn_grain_rows_have_no_ordered_metric() -> None:
    barn = replace(_scope("BARN"), barn_id=uuid.uuid4(), barn_code="B1", barn_name="Barn 1")
    query = _FakeQuery(_steady_then(barn, 500), {barn.key: date(2026, 1, 1)})
    row = _read(_build(query), grain="barn").items[0]  # type: ignore[attr-defined]
    assert row.ordered is None
    assert row.consumed.evaluation.status == TRACKING_STATUS_ABOVE
    assert {call["grain"] for call in query.calls} == {"barn"}


def test_summary_counts_above_now_and_below_last_period() -> None:
    hot = _scope("HOT")
    cold = _scope("COLD")
    fresh = _scope("FRESH")
    totals = [
        *(_total(hot, date(2026, month, 1), 100) for month in (5, 6, 7, 8)),
        _total(hot, date(2026, 9, 1), 500),
        *(_total(cold, date(2026, month, 1), 100) for month in (5, 6, 7)),
        _total(cold, date(2026, 8, 1), 5),
        _total(cold, date(2026, 9, 1), 70),
        _total(fresh, date(2026, 9, 1), 10),
    ]
    first = {hot.key: date(2026, 1, 1), cold.key: date(2026, 1, 1), fresh.key: date(2026, 9, 2)}
    query = _FakeQuery(totals, first)
    query.drafts = 4
    summary = _build(query).summarize(
        tenant_id=TENANT_ID, user_id=USER_ID, command=ListConsumptionTrackingCommand(as_of=AS_OF)
    )
    assert (summary.rows, summary.above, summary.below, summary.insufficient_history) == (3, 1, 1, 1)
    consumed = next(count for count in summary.by_metric if count.metric == "consumed")
    assert (consumed.above, consumed.below) == (1, 1)
    assert summary.replenishment_drafts == 4
    assert len([call for call in query.calls if "granularity" in call]) == 1  # one ledger read serves both periods


def test_the_summary_hides_drafts_without_replenishment_and_is_zero_for_an_empty_horizon() -> None:
    command = ListConsumptionTrackingCommand(as_of=AS_OF)
    off = _build(_FakeQuery([], {}), _settings(replenishment_module_enabled=False)).summarize(
        tenant_id=TENANT_ID, user_id=USER_ID, command=command
    )
    assert off.replenishment_drafts is None

    empty = _build(_FakeQuery([], {}), grants=_FakeGrants(())).summarize(
        tenant_id=TENANT_ID, user_id=USER_ID, command=command
    )
    assert (empty.rows, empty.above, empty.below, empty.stock_outs) == (0, 0, 0, 0)
    assert empty.scope.empty is True


def test_disabled_consume_reports_receipts_as_consumed() -> None:
    item = _scope("FEED")
    totals = [
        *(_total(item, date(2026, month, 1), 0, received=10) for month in (6, 7, 8)),
        _total(item, date(2026, 9, 1), 0, received=40),
    ]
    first = {item.key: date(2026, 6, 1)}
    command = ListConsumptionTrackingCommand(as_of=AS_OF)
    off = _handler(totals, first, consume_module_enabled=False).handle(
        tenant_id=TENANT_ID, user_id=USER_ID, command=command
    )
    row = off.items[0]
    assert row.consumed.evaluation.current == Decimal(40)
    assert row.received.evaluation.current == Decimal(40)
    assert "consumed" not in row.band.alerting
    assert "consumption_follows_receipts" in off.notes

    on = _handler(totals, first).handle(tenant_id=TENANT_ID, user_id=USER_ID, command=command)
    assert on.items[0].consumed.evaluation.current == Decimal(0)
    assert "consumption_follows_receipts" not in on.notes
