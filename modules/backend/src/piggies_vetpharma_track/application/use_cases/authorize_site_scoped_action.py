"""Authorize approval and dispatch using live site-scoped grants (FR-1.4)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TypeVar, cast
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import (
    LocationScopeRef,
    LocationSiteResolver,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import (
    assert_any_grant_at_site,
    assert_any_permission_at_any_site,
    assert_any_permission_at_site,
    assert_can_approve_at_site,
    assert_can_write_ledger_at_site,
    assert_has_role_at_site,
    assert_is_tenant_admin,
    assert_permission_at_any_site,
    assert_permission_at_site,
    has_any_permission_at_site,
    has_tenant_admin,
)
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import (
    COMPLIANCE_MANAGE,
    REPLENISHMENT_MANAGE,
)
from piggies_vetpharma_track.domain.identity.roles import ROLE_LEDGER_WRITER

_T = TypeVar("_T")


@dataclass(frozen=True, slots=True)
class AuthorizeLocationRoleCommand:
    """Authorize a role at a location that resolves to a farm/site."""

    role_code: str
    location: LocationScopeRef


@dataclass(frozen=True, slots=True)
class AuthorizeSiteActionCommand:
    """Authorize approval or dispatch against a location scope."""

    location: LocationScopeRef


class AuthorizeSiteScopedActionHandler:
    """Reload grants from persistence, resolve location → site, then assert.

    JWT ``site_roles`` claims are ignored for the decision so revoked grants
    fail closed immediately.

    ``tenant_admin`` is tenant-wide and may perform any site-scoped operational
    action within the tenant (still isolated by RLS / tenant_id).
    """

    def __init__(
        self,
        *,
        grants: SiteRoleGrantRepository,
        locations: LocationSiteResolver,
    ) -> None:
        self._grants = grants
        self._locations = locations

    def _live_grants(self, context: AuthContext) -> tuple[SiteRoleGrant, ...]:
        return self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )

    def is_tenant_admin(self, context: AuthContext) -> bool:
        """True when the caller currently holds ``tenant_admin`` in persistence."""
        return has_tenant_admin(self._live_grants(context))

    def assert_tenant_admin(self, context: AuthContext) -> None:
        """Reject callers whose ``tenant_admin`` grant is missing or revoked in persistence."""
        assert_is_tenant_admin(self._live_grants(context))

    def _stored(self, context: AuthContext) -> dict[str, frozenset[str]]:
        loader = getattr(self._grants, "stored_permissions", None)
        if loader is None:
            return {}
        return cast(dict[str, frozenset[str]], loader(tenant_id=context.tenant_id))

    def _resolve_site(self, context: AuthContext, command: AuthorizeSiteActionCommand) -> UUID:
        return self._locations.resolve_site_id(
            tenant_id=context.tenant_id,
            location=command.location,
        )

    def assert_role(self, context: AuthContext, command: AuthorizeLocationRoleCommand) -> UUID:
        """Assert ``role_code`` at the resolved site; return that ``site_id``."""
        site_id = self._locations.resolve_site_id(
            tenant_id=context.tenant_id,
            location=command.location,
        )
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_has_role_at_site(live_grants, role_code=command.role_code, site_id=site_id)
        return site_id

    def assert_approval(self, context: AuthContext, command: AuthorizeSiteActionCommand) -> UUID:
        """Reject cross-scope approval with AuthorizationError (→ HTTP 403)."""
        site_id = self._resolve_site(context, command)
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_can_approve_at_site(live_grants, site_id=site_id)
        return site_id

    def assert_dispatch(self, context: AuthContext, command: AuthorizeSiteActionCommand) -> UUID:
        """Reject cross-scope dispatch with AuthorizationError (→ HTTP 403)."""
        return self.assert_permission(context, command, REPLENISHMENT_MANAGE)

    def assert_permission(
        self,
        context: AuthContext,
        command: AuthorizeSiteActionCommand,
        permission: str,
    ) -> UUID:
        """Require ``permission`` at the resolved site (built-in role or custom role)."""
        site_id = self._resolve_site(context, command)
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_permission_at_site(
            live_grants,
            permission=permission,
            site_id=site_id,
            stored=self._stored(context),
        )
        return site_id

    def assert_any_permission(
        self,
        context: AuthContext,
        command: AuthorizeSiteActionCommand,
        permissions: tuple[str, ...],
    ) -> UUID:
        """Require any one of ``permissions`` at the resolved site."""
        site_id = self._resolve_site(context, command)
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_any_permission_at_site(
            live_grants,
            permissions=permissions,
            site_id=site_id,
            stored=self._stored(context),
        )
        return site_id

    def assert_any_permission_any_site(self, context: AuthContext, permissions: tuple[str, ...]) -> None:
        """Require any one of ``permissions`` at some site (tenant-wide list reads)."""
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return
        assert_any_permission_at_any_site(
            live_grants,
            permissions=permissions,
            stored=self._stored(context),
        )

    def sites_with_any_permission(
        self,
        context: AuthContext,
        permissions: tuple[str, ...],
    ) -> tuple[UUID, ...] | None:
        """Sites where the caller holds any of ``permissions``.

        ``None`` means tenant-wide (tenant_admin). An empty tuple means no
        reachable sites — callers should fail closed.
        """
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return None
        stored = self._stored(context)
        return tuple(
            sorted(
                {
                    grant.site_id
                    for grant in live_grants
                    if has_any_permission_at_site(
                        (grant,),
                        permissions=permissions,
                        site_id=grant.site_id,
                        stored=stored,
                    )
                }
            )
        )

    def filter_by_bin_sites(
        self,
        context: AuthContext,
        *,
        permissions: tuple[str, ...],
        items: Iterable[_T],
        bin_ids_of: Callable[[_T], tuple[UUID, ...]],
    ) -> tuple[_T, ...]:
        """Require any of ``permissions`` at some site, then filter items to allowed sites."""
        self.assert_any_permission_any_site(context, permissions)
        allowed_sites = self.sites_with_any_permission(context, permissions)
        item_tuple = tuple(items)
        if allowed_sites is None:
            return item_tuple
        if not allowed_sites:
            return ()
        allowed_set = set(allowed_sites)
        all_bin_ids = {bin_id for item in item_tuple for bin_id in bin_ids_of(item)}
        if not all_bin_ids:
            return ()
        batch_resolver = getattr(self._locations, "resolve_bin_sites", None)
        if batch_resolver is not None:
            bin_sites = cast(dict[UUID, UUID], batch_resolver(tenant_id=context.tenant_id, bin_ids=all_bin_ids))
        else:
            bin_sites = {
                bin_id: self._locations.resolve_site_id(
                    tenant_id=context.tenant_id,
                    location=LocationScopeRef(bin_id=bin_id),
                )
                for bin_id in all_bin_ids
            }
        return tuple(
            item for item in item_tuple if any(bin_sites.get(bin_id) in allowed_set for bin_id in bin_ids_of(item))
        )

    def assert_ledger_write(
        self,
        context: AuthContext,
        command: AuthorizeSiteActionCommand,
        permission: str | None = None,
    ) -> UUID:
        """Reject cross-scope ledger writes with AuthorizationError (→ HTTP 403).

        ``permission`` narrows the gate to one catalog capability. Omit it to
        keep the historical inventory_manager check.
        """
        if permission is not None:
            return self.assert_permission(context, command, permission)
        site_id = self._resolve_site(context, command)
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_can_write_ledger_at_site(live_grants, site_id=site_id)
        return site_id

    def assert_site_access(self, context: AuthContext, command: AuthorizeSiteActionCommand) -> UUID:
        """Require any grant at the resolved site (worker create paths)."""
        site_id = self._resolve_site(context, command)
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_any_grant_at_site(live_grants, site_id=site_id)
        return site_id

    def assert_vfd_manage(self, context: AuthContext, command: AuthorizeSiteActionCommand) -> UUID:
        """Reject cross-scope VFD issue/revoke with AuthorizationError (→ HTTP 403)."""
        return self.assert_permission(context, command, COMPLIANCE_MANAGE)

    def assert_any_site_ledger_write(self, context: AuthContext, permission: str | None = None) -> None:
        """Require a capability at any site (tenant-wide job triggers and catalogs)."""
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return
        if permission is not None:
            assert_permission_at_any_site(
                live_grants,
                permission=permission,
                stored=self._stored(context),
            )
            return
        if any(grant.role_code == ROLE_LEDGER_WRITER for grant in live_grants):
            return
        raise AuthorizationError(
            message="Role is not authorized for tenant-wide ledger operations",
            details={"role_code": ROLE_LEDGER_WRITER},
        )

    def assert_any_site_vfd_manage(self, context: AuthContext) -> None:
        """Require compliance capability at any site (tenant-scoped VFD listing)."""
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return
        assert_permission_at_any_site(
            live_grants,
            permission=COMPLIANCE_MANAGE,
            stored=self._stored(context),
        )

    def assert_user_can_approve(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: AuthorizeSiteActionCommand,
    ) -> UUID:
        """Require ``user_id`` holds approver at the resolved site (audit field).

        Tenant-admin does not substitute for another actor's approver grant —
        approval audit identity must still hold the site role (or be admin).
        """
        site_id = self._locations.resolve_site_id(
            tenant_id=tenant_id,
            location=command.location,
        )
        live_grants = self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id)
        if has_tenant_admin(live_grants):
            return site_id
        assert_can_approve_at_site(live_grants, site_id=site_id)
        return site_id
