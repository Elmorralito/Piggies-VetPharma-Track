"""Access-horizon rules for unified search (pure + handler with fakes)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal

from piggies_vetpharma_track.application.ports.global_search import (
    GlobalSearchHit,
    GlobalSearchQuery,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettings
from piggies_vetpharma_track.application.use_cases.search_everything import (
    SearchEverythingCommand,
    SearchEverythingHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import LocationScopeError
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_PROCUREMENT_ORDERS,
    ROLE_PROCUREMENT_RECEIVE,
    ROLE_PROCUREMENT_REQUESTS,
    ROLE_TENANT_ADMIN,
    ROLE_VETERINARIAN,
)
from piggies_vetpharma_track.domain.search import (
    KIND_ITEM,
    KIND_PURCHASE_ORDER,
    KIND_PURCHASE_REQUEST,
    KIND_REPLENISHMENT_REQUEST,
    KIND_TRANSACTION,
    narrow_scope,
    site_scope_for_kind,
)

TENANT_ID = uuid.uuid4()
USER_ID = uuid.uuid4()
SITE_A = uuid.uuid4()
SITE_B = uuid.uuid4()
SITE_C = uuid.uuid4()
BIN_A = uuid.uuid4()
BIN_C = uuid.uuid4()


# ---------------------------------------------------------------- pure rules


def test_tenant_admin_is_unscoped_for_every_kind() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=SITE_A),)
    for kind in (KIND_ITEM, KIND_TRANSACTION, KIND_PURCHASE_ORDER, KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST):
        assert site_scope_for_kind(grants, kind=kind) is None


def test_ledger_rows_need_inventory_manager_at_site() -> None:
    grants = (
        SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),
        SiteRoleGrant(role_code=ROLE_APPROVER, site_id=SITE_B),
    )
    assert site_scope_for_kind(grants, kind=KIND_TRANSACTION) == (SITE_A,)
    assert set(site_scope_for_kind(grants, kind=KIND_PURCHASE_ORDER) or ()) == {SITE_A, SITE_B}
    assert set(site_scope_for_kind(grants, kind=KIND_ITEM) or ()) == {SITE_A, SITE_B}


def test_veterinarian_sees_items_only() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_VETERINARIAN, site_id=SITE_A),)
    assert site_scope_for_kind(grants, kind=KIND_ITEM) == (SITE_A,)
    assert site_scope_for_kind(grants, kind=KIND_TRANSACTION) == ()
    assert site_scope_for_kind(grants, kind=KIND_PURCHASE_ORDER) == ()
    assert site_scope_for_kind(grants, kind=KIND_PURCHASE_REQUEST) == ()
    assert site_scope_for_kind(grants, kind=KIND_REPLENISHMENT_REQUEST) == ()


def test_isolated_procurement_roles_scope_their_kinds() -> None:
    orders = (SiteRoleGrant(role_code=ROLE_PROCUREMENT_ORDERS, site_id=SITE_A),)
    receive = (SiteRoleGrant(role_code=ROLE_PROCUREMENT_RECEIVE, site_id=SITE_B),)
    requests = (SiteRoleGrant(role_code=ROLE_PROCUREMENT_REQUESTS, site_id=SITE_C),)
    assert site_scope_for_kind(orders, kind=KIND_PURCHASE_ORDER) == (SITE_A,)
    assert site_scope_for_kind(orders, kind=KIND_PURCHASE_REQUEST) == ()
    assert site_scope_for_kind(receive, kind=KIND_PURCHASE_ORDER) == (SITE_B,)
    assert site_scope_for_kind(receive, kind=KIND_PURCHASE_REQUEST) == ()
    assert site_scope_for_kind(requests, kind=KIND_PURCHASE_REQUEST) == (SITE_C,)
    assert site_scope_for_kind(requests, kind=KIND_PURCHASE_ORDER) == ()
    assert site_scope_for_kind(orders, kind=KIND_ITEM) == (SITE_A,)


def test_no_grants_means_nothing() -> None:
    assert site_scope_for_kind((), kind=KIND_ITEM) == ()


def test_role_outside_the_matrix_returns_no_hits() -> None:
    """A grant that matches no kind cannot search, even with author: and free text."""
    grants = (SiteRoleGrant(role_code="night_watch", site_id=SITE_A),)
    handler, fakes = _handler(grants)
    result = handler.handle(_context(), SearchEverythingCommand(q="feed author:me"))
    assert result.items == ()
    assert all(fake.calls == [] for fake in fakes.values())


def test_site_filter_never_widens_scope() -> None:
    assert narrow_scope(None, site_id=SITE_A) == (SITE_A,)
    assert narrow_scope((SITE_A, SITE_B), site_id=SITE_A) == (SITE_A,)
    assert narrow_scope((SITE_A, SITE_B), site_id=SITE_C) == ()
    assert narrow_scope((SITE_A,), site_id=None) == (SITE_A,)


# ------------------------------------------------------------ handler fakes


class _FakeSource:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.calls: list[GlobalSearchQuery] = []

    def search(self, *, tenant_id: uuid.UUID, query: GlobalSearchQuery) -> Sequence[GlobalSearchHit]:
        del tenant_id
        self.calls.append(query)
        return (
            GlobalSearchHit(
                kind=self.kind,
                id=uuid.uuid4(),
                title=f"{self.kind} hit",
                subtitle="",
                quantity=Decimal(1),
            ),
        )


class _FakeGrants:
    def __init__(self, grants: tuple[SiteRoleGrant, ...]) -> None:
        self._grants = grants

    def list_for_user(self, *, tenant_id: uuid.UUID, user_id: uuid.UUID) -> tuple[SiteRoleGrant, ...]:
        del tenant_id, user_id
        return self._grants


class _FakeSettings:
    def __init__(self, *, replenishment: bool = True) -> None:
        self._replenishment = replenishment

    def get(self, *, tenant_id: uuid.UUID) -> TenantSettings:
        return TenantSettings(
            tenant_id=tenant_id,
            allow_access_requests=True,
            pen_bin_hierarchy_enabled=False,
            compliance_module_enabled=True,
            replenishment_module_enabled=self._replenishment,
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


class _FakeLocations:
    """bin → site map; unknown bins raise like the SQL resolver does."""

    def __init__(self, mapping: dict[uuid.UUID, uuid.UUID]) -> None:
        self._mapping = mapping

    def resolve_site_id(self, *, tenant_id: uuid.UUID, location: LocationScopeRef) -> uuid.UUID:
        del tenant_id
        assert location.bin_id is not None
        if location.bin_id not in self._mapping:
            raise LocationScopeError(message="bin not found", details={})
        return self._mapping[location.bin_id]


def _context() -> AuthContext:
    return AuthContext(tenant_id=TENANT_ID, user_id=USER_ID, email="u@t.test", role_codes=())


def _handler(
    grants: tuple[SiteRoleGrant, ...],
    *,
    sources: Sequence[_FakeSource] | None = None,
) -> tuple[SearchEverythingHandler, dict[str, _FakeSource]]:
    fakes = (
        list(sources)
        if sources is not None
        else [
            _FakeSource(KIND_ITEM),
            _FakeSource(KIND_TRANSACTION),
            _FakeSource(KIND_PURCHASE_ORDER),
            _FakeSource(KIND_PURCHASE_REQUEST),
            _FakeSource(KIND_REPLENISHMENT_REQUEST),
        ]
    )
    handler = SearchEverythingHandler(
        sources=fakes,
        grants=_FakeGrants(grants),
        settings=_FakeSettings(),
        locations=_FakeLocations({BIN_A: SITE_A, BIN_C: SITE_C}),
    )
    return handler, {fake.kind: fake for fake in fakes}


def test_user_without_grants_gets_nothing_and_no_source_is_queried() -> None:
    handler, fakes = _handler(())
    result = handler.handle(_context(), SearchEverythingCommand(q="feed"))
    assert result.items == ()
    assert result.site_ids == ()
    assert all(fake.calls == [] for fake in fakes.values())


def test_each_kind_is_scoped_by_its_own_role_matrix() -> None:
    grants = (
        SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),
        SiteRoleGrant(role_code=ROLE_APPROVER, site_id=SITE_B),
    )
    handler, fakes = _handler(grants)
    result = handler.handle(_context(), SearchEverythingCommand(q="feed"))

    assert fakes[KIND_TRANSACTION].calls[0].site_ids == (SITE_A,)
    assert set(fakes[KIND_PURCHASE_ORDER].calls[0].site_ids or ()) == {SITE_A, SITE_B}
    assert set(fakes[KIND_ITEM].calls[0].site_ids or ()) == {SITE_A, SITE_B}
    assert {hit.kind for hit in result.items} == {
        KIND_ITEM,
        KIND_TRANSACTION,
        KIND_PURCHASE_ORDER,
        KIND_PURCHASE_REQUEST,
        KIND_REPLENISHMENT_REQUEST,
    }
    assert set(result.site_ids or ()) == {SITE_A, SITE_B}


def test_kinds_outside_role_horizon_are_skipped_entirely() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_VETERINARIAN, site_id=SITE_A),)
    handler, fakes = _handler(grants)
    result = handler.handle(_context(), SearchEverythingCommand(q="feed"))

    assert fakes[KIND_ITEM].calls[0].site_ids == (SITE_A,)
    assert fakes[KIND_TRANSACTION].calls == []
    assert fakes[KIND_PURCHASE_ORDER].calls == []
    assert fakes[KIND_PURCHASE_REQUEST].calls == []
    assert fakes[KIND_REPLENISHMENT_REQUEST].calls == []
    assert {hit.kind for hit in result.items} == {KIND_ITEM}


def test_bin_bias_is_dropped_when_bin_is_outside_horizon() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)
    handler, fakes = _handler(grants)

    inside = handler.handle(_context(), SearchEverythingCommand(q="feed", bin_id=BIN_A))
    assert inside.bin_id == BIN_A
    assert fakes[KIND_ITEM].calls[-1].bin_id == BIN_A

    outside = handler.handle(_context(), SearchEverythingCommand(q="feed", bin_id=BIN_C))
    assert outside.bin_id is None
    assert fakes[KIND_ITEM].calls[-1].bin_id is None

    unknown = handler.handle(_context(), SearchEverythingCommand(q="feed", bin_id=uuid.uuid4()))
    assert unknown.bin_id is None


def test_tenant_admin_keeps_any_known_bin_bias() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=SITE_A),)
    handler, fakes = _handler(grants)
    result = handler.handle(_context(), SearchEverythingCommand(q="feed", bin_id=BIN_C))
    assert result.bin_id == BIN_C
    assert result.site_ids is None
    assert fakes[KIND_TRANSACTION].calls[0].site_ids is None


def test_site_filter_narrows_but_cannot_escape_horizon() -> None:
    grants = (
        SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),
        SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_B),
    )
    handler, fakes = _handler(grants)

    narrowed = handler.handle(_context(), SearchEverythingCommand(q="feed", site_id=SITE_B))
    assert fakes[KIND_TRANSACTION].calls[-1].site_ids == (SITE_B,)
    assert narrowed.site_ids == (SITE_B,)

    escaped = handler.handle(_context(), SearchEverythingCommand(q="feed", site_id=SITE_C))
    assert escaped.items == ()
    assert escaped.site_ids == ()
    assert len(fakes[KIND_TRANSACTION].calls) == 1


def test_replenishment_kind_hidden_when_module_disabled() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=SITE_A),)
    fakes = [_FakeSource(KIND_ITEM), _FakeSource(KIND_REPLENISHMENT_REQUEST)]
    handler = SearchEverythingHandler(
        sources=fakes,
        grants=_FakeGrants(grants),
        settings=_FakeSettings(replenishment=False),
        locations=_FakeLocations({}),
    )
    result = handler.handle(_context(), SearchEverythingCommand(q="feed"))
    assert KIND_REPLENISHMENT_REQUEST not in result.kinds
    assert fakes[1].calls == []


def test_author_me_forwards_caller_user_id() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)
    handler, fakes = _handler(grants)
    result = handler.handle(_context(), SearchEverythingCommand(q="author:me"))

    assert result.items
    for kind in (
        KIND_ITEM,
        KIND_TRANSACTION,
        KIND_PURCHASE_ORDER,
        KIND_PURCHASE_REQUEST,
        KIND_REPLENISHMENT_REQUEST,
    ):
        assert fakes[kind].calls[0].author_user_id == USER_ID
        assert fakes[kind].calls[0].author_q is None
        assert fakes[kind].calls[0].q == ""


def test_author_prefix_forwards_substring() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)
    handler, fakes = _handler(grants)
    handler.handle(_context(), SearchEverythingCommand(q="by:jordan txn"))

    assert fakes[KIND_TRANSACTION].calls[0].author_q == "jordan"
    assert fakes[KIND_TRANSACTION].calls[0].author_user_id is None
    assert fakes[KIND_TRANSACTION].calls[0].q == ""


def test_created_bounds_forwarded_to_sources() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)
    handler, fakes = _handler(grants)
    handler.handle(_context(), SearchEverythingCommand(q="created:>=2024-01-01"))

    bounds = fakes[KIND_ITEM].calls[0].created_bounds
    assert len(bounds) == 1
    assert bounds[0].op == ">="
    assert bounds[0].instant.year == 2024


def test_structured_filters_do_not_bypass_empty_grants() -> None:
    handler, fakes = _handler(())
    for q in ("author:me", "created:>=2024-01-01", "deleted:true", "by:jordan txn"):
        result = handler.handle(_context(), SearchEverythingCommand(q=q))
        assert result.items == ()
        assert result.site_ids == ()
        assert all(fake.calls == [] for fake in fakes.values())


def test_structured_filters_still_respect_kind_role_matrix() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_VETERINARIAN, site_id=SITE_A),)
    handler, fakes = _handler(grants)
    result = handler.handle(
        _context(),
        SearchEverythingCommand(q="author:me created:>=2024-01-01 deleted:true"),
    )

    assert fakes[KIND_ITEM].calls[0].site_ids == (SITE_A,)
    assert fakes[KIND_ITEM].calls[0].author_user_id == USER_ID
    assert fakes[KIND_ITEM].calls[0].deleted_presence is True
    assert fakes[KIND_TRANSACTION].calls == []
    assert fakes[KIND_PURCHASE_ORDER].calls == []
    assert fakes[KIND_PURCHASE_REQUEST].calls == []
    assert fakes[KIND_REPLENISHMENT_REQUEST].calls == []
    assert {hit.kind for hit in result.items} == {KIND_ITEM}


def test_structured_filters_cannot_escape_site_horizon() -> None:
    grants = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)
    handler, fakes = _handler(grants)
    result = handler.handle(
        _context(),
        SearchEverythingCommand(q="author:me created:>=2024-01-01", site_id=SITE_C),
    )
    assert result.items == ()
    assert result.site_ids == ()
    assert all(fake.calls == [] for fake in fakes.values())


def test_out_of_scope_site_tagged_hits_are_stripped() -> None:
    """Defense in depth if a source returns a row outside the kind scope."""

    class _LeakySource(_FakeSource):
        def search(self, *, tenant_id: uuid.UUID, query: GlobalSearchQuery) -> Sequence[GlobalSearchHit]:
            self.calls.append(query)
            del tenant_id
            return (
                GlobalSearchHit(
                    kind=self.kind,
                    id=uuid.uuid4(),
                    title="in scope",
                    subtitle="",
                    site_id=SITE_A,
                ),
                GlobalSearchHit(
                    kind=self.kind,
                    id=uuid.uuid4(),
                    title="leak",
                    subtitle="",
                    site_id=SITE_C,
                ),
            )

    grants = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=SITE_A),)
    leaky = _LeakySource(KIND_TRANSACTION)
    handler, _ = _handler(grants, sources=[leaky])
    result = handler.handle(_context(), SearchEverythingCommand(q="author:me txn"))
    assert len(result.items) == 1
    assert result.items[0].title == "in scope"
    assert result.items[0].site_id == SITE_A
