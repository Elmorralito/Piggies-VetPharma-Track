"""Data scope for Insights: who may see which sites, barns, products, and suppliers.

Scope is layered and only ever narrows. The tenant boundary (row-level security)
is the outer wall and is not modelled here. Inside it:

1. ``insights_site_scope`` turns live role grants into the sites the caller may
   read (``None`` = every site in the tenant, a tuple = explicit sites).
2. A per-user ``ScopeMode`` picks the base: ``inherit_grants`` and ``restricted``
   start from the grant-derived sites, ``tenant`` starts from the whole tenant.
3. In ``restricted`` mode a tenant admin's scope rules narrow that base. Rules in
   the same dimension are OR-ed, rules across dimensions are AND-ed, and a barn
   rule also fixes its site. A rule can never add a site the base lacks.

Anything unknown fails closed: a barn with no known site is dropped, and an
empty site list means the caller sees nothing. Evaluation uses live grants and
stored rules, never the JWT ``role_codes``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.permissions import (
    permission_satisfied,
    permissions_for_role,
)
from piggies_vetpharma_track.domain.identity.roles import ROLE_APPROVER, ROLE_DISPATCH
from piggies_vetpharma_track.domain.search.scope import SiteScope, narrow_scope

SCOPE_MODE_INHERIT_GRANTS = "inherit_grants"
SCOPE_MODE_TENANT = "tenant"
SCOPE_MODE_RESTRICTED = "restricted"
SCOPE_MODES: frozenset[str] = frozenset({SCOPE_MODE_INHERIT_GRANTS, SCOPE_MODE_TENANT, SCOPE_MODE_RESTRICTED})

DIMENSION_SITE = "site"
DIMENSION_BARN = "barn"
DIMENSION_ITEM = "item"
DIMENSION_ITEM_CLASS = "item_class"
DIMENSION_REFERENCE_PRODUCT = "reference_product"
DIMENSION_SUPPLIER = "supplier"
DIMENSION_PRODUCTION_STAGE = "production_stage"
SCOPE_DIMENSIONS: frozenset[str] = frozenset(
    {
        DIMENSION_SITE,
        DIMENSION_BARN,
        DIMENSION_ITEM,
        DIMENSION_ITEM_CLASS,
        DIMENSION_REFERENCE_PRODUCT,
        DIMENSION_SUPPLIER,
        DIMENSION_PRODUCTION_STAGE,
    }
)

# Roles that already reach the stock-balance report today. Keeping them here keeps
# the report's server-side horizon identical to what the navigation gate shows.
BALANCE_READ_ROLES: frozenset[str] = frozenset({ROLE_DISPATCH, ROLE_APPROVER})


@dataclass(frozen=True, slots=True)
class ScopeRule:
    """One narrowing rule: ``value`` is an id (as text) or an item-class code."""

    dimension: str
    value: str

    def __post_init__(self) -> None:
        if self.dimension not in SCOPE_DIMENSIONS:
            msg = f"Unknown scope dimension: {self.dimension!r}"
            raise ValueError(msg)
        if not self.value.strip():
            msg = "Scope rule value must not be blank"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class ResolvedScope:
    """The effective read scope. ``None`` in a field means that dimension is unrestricted."""

    site_ids: SiteScope
    barn_ids: frozenset[UUID] | None = None
    item_ids: frozenset[UUID] | None = None
    item_classes: frozenset[str] | None = None
    reference_product_ids: frozenset[UUID] | None = None
    supplier_ids: frozenset[UUID] | None = None
    production_stage_ids: frozenset[UUID] | None = None

    @property
    def is_empty(self) -> bool:
        """True when nothing can be read; callers return an empty result."""
        if self.site_ids is not None and not self.site_ids:
            return True
        restricted = (
            self.barn_ids,
            self.item_ids,
            self.item_classes,
            self.reference_product_ids,
            self.supplier_ids,
            self.production_stage_ids,
        )
        return any(values is not None and not values for values in restricted)

    def allows_site(self, site_id: UUID) -> bool:
        """True when ``site_id`` is inside the site scope."""
        return self.site_ids is None or site_id in self.site_ids


def insights_site_scope(
    grants: Iterable[SiteRoleGrant],
    *,
    permissions: Iterable[str] = (),
    roles: Iterable[str] = (),
    stored: Mapping[str, frozenset[str]] | None = None,
) -> SiteScope:
    """Sites where a grant carries any of ``permissions`` or is one of ``roles``.

    ``None`` means tenant-wide (tenant_admin); an empty tuple means no site.
    """
    materialised = tuple(grants)
    if has_tenant_admin(materialised):
        return None
    wanted_permissions = frozenset(permissions)
    wanted_roles = frozenset(roles)
    return tuple(
        sorted(
            {
                grant.site_id
                for grant in materialised
                if grant.role_code in wanted_roles
                or any(
                    permission_satisfied(permissions_for_role(grant.role_code, stored), permission)
                    for permission in wanted_permissions
                )
            }
        )
    )


def base_site_scope(mode: str, grant_scope: SiteScope) -> SiteScope:
    """Starting site scope for a user's ``mode``. Unknown modes fall back to grants."""
    return None if mode == SCOPE_MODE_TENANT else grant_scope


def _values(rules: Iterable[ScopeRule], dimension: str) -> frozenset[str] | None:
    found = frozenset(rule.value.strip() for rule in rules if rule.dimension == dimension)
    return found or None


def _uuids(values: frozenset[str] | None) -> frozenset[UUID] | None:
    if values is None:
        return None
    parsed: set[UUID] = set()
    for value in values:
        try:
            parsed.add(UUID(value))
        except ValueError:
            continue  # an unreadable id grants nothing
    return frozenset(parsed)


def _apply_site_rules(scope: SiteScope, site_values: frozenset[UUID] | None) -> SiteScope:
    if site_values is None:
        return scope
    if scope is None:
        return tuple(sorted(site_values))
    return tuple(sorted(site_values.intersection(scope)))


def resolve_scope(
    *,
    mode: str,
    grant_scope: SiteScope,
    rules: Iterable[ScopeRule] = (),
    barn_sites: Mapping[UUID, UUID] | None = None,
    requested_site_id: UUID | None = None,
) -> ResolvedScope:
    """Combine the base scope with rules and an optional requested site.

    ``barn_sites`` maps every barn id to its site so a barn rule can fix its site
    without a lookup in the domain. A requested site only narrows the result.
    """
    scope = base_site_scope(mode, grant_scope)
    if mode != SCOPE_MODE_RESTRICTED:
        return ResolvedScope(site_ids=narrow_scope(scope, site_id=requested_site_id))

    materialised = tuple(rules)
    scope = _apply_site_rules(scope, _uuids(_values(materialised, DIMENSION_SITE)))

    barn_ids = _uuids(_values(materialised, DIMENSION_BARN))
    if barn_ids is not None:
        known = barn_sites or {}
        kept = {barn: known[barn] for barn in barn_ids if barn in known and (scope is None or known[barn] in scope)}
        barn_ids = frozenset(kept)
        scope = tuple(sorted(set(kept.values())))

    return ResolvedScope(
        site_ids=narrow_scope(scope, site_id=requested_site_id),
        barn_ids=barn_ids,
        item_ids=_uuids(_values(materialised, DIMENSION_ITEM)),
        item_classes=_values(materialised, DIMENSION_ITEM_CLASS),
        reference_product_ids=_uuids(_values(materialised, DIMENSION_REFERENCE_PRODUCT)),
        supplier_ids=_uuids(_values(materialised, DIMENSION_SUPPLIER)),
        production_stage_ids=_uuids(_values(materialised, DIMENSION_PRODUCTION_STAGE)),
    )
