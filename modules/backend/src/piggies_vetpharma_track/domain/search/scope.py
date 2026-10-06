"""Access horizon for unified search: which sites each kind may be read from.

Search is a read, but it must not reveal rows a caller could not reach through
the dedicated screens. The matrix below mirrors the navigation gates: ledger
rows need an inventory_manager grant, purchase orders need inventory_manager,
approver, or the isolated PO/receive roles, purchase requests need
inventory_manager, approver, or procurement_requests, and catalog items are
visible to anyone holding any grant (their on-hand/lot context is still
limited to granted sites).

Structured query filters (``author:``, ``created:>=…``, ``deleted:…``) are
orthogonal to this matrix: they narrow residual predicates only and must never
bypass kind or site scope. Evaluation uses *live* ``SiteRoleGrant`` rows, not
cached JWT ``role_codes``.
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_LEDGER_WRITER,
    ROLE_PROCUREMENT_ORDERS,
    ROLE_PROCUREMENT_RECEIVE,
    ROLE_PROCUREMENT_REQUESTS,
    ROLE_VETERINARIAN,
)
from piggies_vetpharma_track.domain.search.kinds import (
    KIND_ITEM,
    KIND_PURCHASE_ORDER,
    KIND_PURCHASE_REQUEST,
    KIND_REPLENISHMENT_REQUEST,
    KIND_TRANSACTION,
)

_ANY_SITE_ROLE: frozenset[str] = frozenset(
    {
        ROLE_DISPATCH,
        ROLE_APPROVER,
        ROLE_VETERINARIAN,
        ROLE_PROCUREMENT_REQUESTS,
        ROLE_PROCUREMENT_ORDERS,
        ROLE_PROCUREMENT_RECEIVE,
    }
)

# Role codes whose site grants unlock each kind.
KIND_ROLE_MATRIX: dict[str, frozenset[str]] = {
    KIND_ITEM: _ANY_SITE_ROLE,
    KIND_TRANSACTION: frozenset({ROLE_LEDGER_WRITER}),
    KIND_PURCHASE_ORDER: frozenset({ROLE_DISPATCH, ROLE_APPROVER, ROLE_PROCUREMENT_ORDERS, ROLE_PROCUREMENT_RECEIVE}),
    KIND_PURCHASE_REQUEST: frozenset({ROLE_DISPATCH, ROLE_APPROVER, ROLE_PROCUREMENT_REQUESTS}),
    KIND_REPLENISHMENT_REQUEST: frozenset({ROLE_DISPATCH, ROLE_APPROVER}),
}

# ``None`` means tenant-wide (tenant_admin); a tuple is the explicit site list.
SiteScope = tuple[UUID, ...] | None


def granted_site_ids(grants: Iterable[SiteRoleGrant]) -> tuple[UUID, ...]:
    """All sites where the caller holds any grant (the outer access horizon)."""
    return tuple(sorted({grant.site_id for grant in grants}))


def site_scope_for_kind(grants: Iterable[SiteRoleGrant], *, kind: str) -> SiteScope:
    """Sites the caller may read ``kind`` from; empty tuple means nothing."""
    materialised = tuple(grants)
    if has_tenant_admin(materialised):
        return None
    allowed_roles = KIND_ROLE_MATRIX.get(kind, frozenset())
    return tuple(sorted({grant.site_id for grant in materialised if grant.role_code in allowed_roles}))


def narrow_scope(scope: SiteScope, *, site_id: UUID | None) -> SiteScope:
    """Apply an explicit site filter without ever widening ``scope``."""
    if site_id is None:
        return scope
    if scope is None:
        return (site_id,)
    return (site_id,) if site_id in scope else ()


def is_site_within_scope(scope: SiteScope, *, site_id: UUID) -> bool:
    """True when ``site_id`` is reachable under ``scope``."""
    return scope is None or site_id in scope
