"""Authorize approval and dispatch using live site-scoped grants (FR-1.4)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import (
    LocationScopeRef,
    LocationSiteResolver,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import (
    assert_any_grant_at_site,
    assert_can_approve_at_site,
    assert_can_dispatch_at_site,
    assert_can_manage_vfd_at_site,
    assert_can_write_ledger_at_site,
    assert_has_role_at_site,
    has_tenant_admin,
)
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import ROLE_LEDGER_WRITER, ROLE_VETERINARIAN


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
        site_id = self._resolve_site(context, command)
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_can_dispatch_at_site(live_grants, site_id=site_id)
        return site_id

    def assert_ledger_write(self, context: AuthContext, command: AuthorizeSiteActionCommand) -> UUID:
        """Reject cross-scope ledger writes with AuthorizationError (→ HTTP 403)."""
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
        site_id = self._resolve_site(context, command)
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return site_id
        assert_can_manage_vfd_at_site(live_grants, site_id=site_id)
        return site_id

    def assert_any_site_ledger_write(self, context: AuthContext) -> None:
        """Require inventory_manager at any site (tenant-wide job triggers)."""
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return
        if any(grant.role_code == ROLE_LEDGER_WRITER for grant in live_grants):
            return
        raise AuthorizationError(
            message="Role is not authorized for tenant-wide ledger operations",
            details={"role_code": ROLE_LEDGER_WRITER},
        )

    def assert_any_site_vfd_manage(self, context: AuthContext) -> None:
        """Require veterinarian at any site (tenant-scoped VFD listing helpers)."""
        live_grants = self._live_grants(context)
        if has_tenant_admin(live_grants):
            return
        if any(grant.role_code == ROLE_VETERINARIAN for grant in live_grants):
            return
        raise AuthorizationError(
            message="Role is not authorized for VFD operations",
            details={"role_code": ROLE_VETERINARIAN},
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
