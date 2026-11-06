"""Insights data scope: grants → sites, modes, and narrowing rules (pure, no database)."""

from __future__ import annotations

import uuid

import pytest

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.permissions import (
    BUILTIN_ROLE_PERMISSIONS,
    INSIGHTS_COST_VIEW,
    INSIGHTS_VIEW,
    PERMISSION_CODES,
)
from piggies_vetpharma_track.domain.identity.roles import (
    KNOWN_ROLE_CODES,
    ROLE_APPROVER,
    ROLE_DIRECTOR,
    ROLE_DISPATCH,
    ROLE_TENANT_ADMIN,
    ROLE_VETERINARIAN,
)
from piggies_vetpharma_track.domain.insights import (
    BALANCE_READ_ROLES,
    SCOPE_MODE_INHERIT_GRANTS,
    SCOPE_MODE_RESTRICTED,
    SCOPE_MODE_TENANT,
    ResolvedScope,
    ScopeRule,
    insights_site_scope,
    resolve_scope,
)

SITE_A, SITE_B, SITE_C = (uuid.uuid4() for _ in range(3))
BARN_A1, BARN_A2, BARN_B1 = (uuid.uuid4() for _ in range(3))
BARN_SITES = {BARN_A1: SITE_A, BARN_A2: SITE_A, BARN_B1: SITE_B}


def _grant(role: str, site: uuid.UUID) -> SiteRoleGrant:
    return SiteRoleGrant(role_code=role, site_id=site)


def _restricted(
    *rules: ScopeRule,
    grant_scope: tuple[uuid.UUID, ...] | None,
    barn_sites: dict[uuid.UUID, uuid.UUID] | None = None,
) -> ResolvedScope:
    return resolve_scope(mode=SCOPE_MODE_RESTRICTED, grant_scope=grant_scope, rules=rules, barn_sites=barn_sites)


def test_the_director_role_is_registered_and_no_other_role_gains_insights() -> None:
    assert ROLE_DIRECTOR in KNOWN_ROLE_CODES
    assert {INSIGHTS_VIEW, INSIGHTS_COST_VIEW} <= PERMISSION_CODES
    assert BUILTIN_ROLE_PERMISSIONS[ROLE_DIRECTOR] == {INSIGHTS_VIEW, INSIGHTS_COST_VIEW}
    # Configuring and assigning scope are not part of the director bundle.
    assert "insights.configure" not in BUILTIN_ROLE_PERMISSIONS[ROLE_DIRECTOR]
    assert "insights.scope.assign" not in BUILTIN_ROLE_PERMISSIONS[ROLE_DIRECTOR]
    for role, permissions in BUILTIN_ROLE_PERMISSIONS.items():
        if role != ROLE_DIRECTOR:
            assert not {p for p in permissions if p.startswith("insights.")}, role


def test_the_site_scope_comes_from_grants_and_permissions() -> None:
    assert insights_site_scope([_grant(ROLE_TENANT_ADMIN, SITE_A)], permissions=(INSIGHTS_VIEW,)) is None

    grants = [_grant(ROLE_DISPATCH, SITE_A), _grant(ROLE_APPROVER, SITE_B), _grant(ROLE_VETERINARIAN, SITE_C)]
    matching = insights_site_scope(grants, permissions=(INSIGHTS_VIEW,), roles=BALANCE_READ_ROLES)
    assert matching == tuple(sorted((SITE_A, SITE_B)))  # matching roles only

    director = insights_site_scope(
        [_grant(ROLE_DIRECTOR, SITE_B)], permissions=(INSIGHTS_VIEW,), roles=BALANCE_READ_ROLES
    )
    assert director == (SITE_B,)  # through the permission, not the role list

    custom = [_grant("auditor", SITE_C)]
    assert insights_site_scope(custom, permissions=(INSIGHTS_VIEW,)) == ()
    stored = {"auditor": frozenset({INSIGHTS_VIEW})}
    assert insights_site_scope(custom, permissions=(INSIGHTS_VIEW,), stored=stored) == (SITE_C,)

    assert insights_site_scope([], permissions=(INSIGHTS_VIEW,)) == ()  # no grants is empty, not tenant-wide


def test_the_mode_sets_the_base_scope_and_a_requested_site_only_narrows_it() -> None:
    inherited = resolve_scope(
        mode=SCOPE_MODE_INHERIT_GRANTS,
        grant_scope=(SITE_A, SITE_B),
        rules=[ScopeRule("site", str(SITE_A))],
    )
    assert inherited.site_ids == (SITE_A, SITE_B)  # rules are ignored

    everything = resolve_scope(mode=SCOPE_MODE_TENANT, grant_scope=())
    assert everything.site_ids is None
    assert not everything.is_empty

    inside = resolve_scope(mode=SCOPE_MODE_INHERIT_GRANTS, grant_scope=(SITE_A, SITE_B), requested_site_id=SITE_B)
    assert inside.site_ids == (SITE_B,)
    outside = resolve_scope(mode=SCOPE_MODE_INHERIT_GRANTS, grant_scope=(SITE_A,), requested_site_id=SITE_B)
    assert (outside.site_ids, outside.is_empty, outside.allows_site(SITE_B)) == ((), True, False)


def test_rules_narrow_the_base_and_never_widen_it() -> None:
    assert _restricted(ScopeRule("site", str(SITE_B)), grant_scope=(SITE_A, SITE_B)).site_ids == (SITE_B,)

    clipped = _restricted(ScopeRule("site", str(SITE_A)), ScopeRule("site", str(SITE_C)), grant_scope=(SITE_A,))
    assert clipped.site_ids == (SITE_A,)  # a rule can never add a site the base lacks
    outside_only = _restricted(ScopeRule("site", str(SITE_C)), grant_scope=(SITE_A,))
    assert (outside_only.site_ids, outside_only.is_empty) == ((), True)

    item_one, item_two = uuid.uuid4(), uuid.uuid4()
    combined = _restricted(
        ScopeRule("site", str(SITE_A)),
        ScopeRule("site", str(SITE_B)),
        ScopeRule("item", str(item_one)),
        ScopeRule("item", str(item_two)),
        ScopeRule("item_class", "feed"),
        grant_scope=(SITE_A, SITE_B),
    )
    assert combined.site_ids == tuple(sorted((SITE_A, SITE_B)))  # one dimension is OR-ed
    assert combined.item_ids == {item_one, item_two}
    assert combined.item_classes == {"feed"}  # dimensions are AND-ed
    assert combined.supplier_ids is None

    with pytest.raises(ValueError, match="dimension"):
        ScopeRule("planet", "x")
    with pytest.raises(ValueError, match="blank"):
        ScopeRule("site", "  ")


def test_barn_rules_fix_their_site_and_unreadable_rules_fail_closed() -> None:
    fixed = _restricted(ScopeRule("barn", str(BARN_A1)), grant_scope=(SITE_A, SITE_B), barn_sites=BARN_SITES)
    assert (fixed.barn_ids, fixed.site_ids) == ({BARN_A1}, (SITE_A,))

    outside = _restricted(ScopeRule("barn", str(BARN_B1)), grant_scope=(SITE_A,), barn_sites=BARN_SITES)
    assert (outside.barn_ids, outside.is_empty) == (frozenset(), True)  # outside the base: dropped

    unknown = _restricted(ScopeRule("barn", str(uuid.uuid4())), grant_scope=None, barn_sites=BARN_SITES)
    assert unknown.is_empty

    unreadable = _restricted(ScopeRule("supplier", "not-a-uuid"), grant_scope=None)
    assert (unreadable.supplier_ids, unreadable.is_empty) == (frozenset(), True)  # grants nothing
