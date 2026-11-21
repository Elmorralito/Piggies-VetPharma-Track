"""Farm/site-scoped role authorization (FR-1.4).

``AuthContext.role_codes`` is display-only. Authorization decisions MUST use
site-scoped grants via these helpers (fresh grants from persistence when called
from application handlers).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import (
    API_TOKENS_MANAGE,
    permission_satisfied,
    permissions_for_role,
)
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_LEDGER_WRITER,
    ROLE_TENANT_ADMIN,
    ROLE_VETERINARIAN,
)


def has_role_at_site(
    grants: Iterable[SiteRoleGrant],
    *,
    role_code: str,
    site_id: UUID,
) -> bool:
    """Return True when ``grants`` include ``role_code`` at ``site_id``."""
    wanted = role_code.strip()
    if not wanted:
        return False
    return any(grant.role_code == wanted and grant.site_id == site_id for grant in grants)


def has_tenant_admin(grants: Iterable[SiteRoleGrant]) -> bool:
    """Return True when ``grants`` include tenant_admin (tenant-wide capability)."""
    return any(grant.role_code == ROLE_TENANT_ADMIN for grant in grants)


def has_api_token_permission(
    grants: Iterable[SiteRoleGrant],
    stored: Mapping[str, frozenset[str]] | None = None,
) -> bool:
    """True when the caller may create and revoke their own API access tokens.

    Organization admin always may. Anyone else needs ``api_tokens.manage`` on a
    live grant. The check uses current grants, not the token that was issued.
    """
    grant_list = tuple(grants)
    if has_tenant_admin(grant_list):
        return True
    return any(
        permission_satisfied(permissions_for_role(grant.role_code, stored), API_TOKENS_MANAGE) for grant in grant_list
    )


def assert_is_tenant_admin(grants: Iterable[SiteRoleGrant]) -> None:
    """Require tenant_admin; raise AuthorizationError when denied."""
    if has_tenant_admin(grants):
        return
    raise AuthorizationError(
        message="Tenant administrator role is required",
        details={"role_code": ROLE_TENANT_ADMIN},
    )


def assert_has_role_at_site(
    grants: Iterable[SiteRoleGrant],
    *,
    role_code: str,
    site_id: UUID,
) -> None:
    """Require a site-scoped role grant; raise AuthorizationError when denied."""
    if has_role_at_site(grants, role_code=role_code, site_id=site_id):
        return
    raise AuthorizationError(
        message="Role is not authorized for this farm/site",
        details={
            "role_code": role_code,
            "site_id": str(site_id),
        },
    )


def assert_can_approve_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Gate replenishment / inventory approval at a farm/site."""
    assert_has_role_at_site(grants, role_code=ROLE_APPROVER, site_id=site_id)


def assert_any_grant_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Require any site-scoped grant at ``site_id`` (e.g. create purchase request)."""
    if has_tenant_admin(grants):
        return
    if any(grant.site_id == site_id for grant in grants):
        return
    raise AuthorizationError(
        message="No role grant at this farm/site",
        details={"site_id": str(site_id)},
    )


def assert_can_dispatch_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Gate replenishment dispatch at a farm/site."""
    assert_has_role_at_site(grants, role_code=ROLE_DISPATCH, site_id=site_id)


def assert_can_write_ledger_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Gate consume / transfer / count ledger writes at a farm/site (NFR-4.3)."""
    assert_has_role_at_site(grants, role_code=ROLE_LEDGER_WRITER, site_id=site_id)


def assert_can_manage_vfd_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Gate VFD issue / revoke at a farm/site (veterinarian grant required)."""
    assert_has_role_at_site(grants, role_code=ROLE_VETERINARIAN, site_id=site_id)


def has_permission_at_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permission: str,
    site_id: UUID,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> bool:
    """True when a grant at ``site_id`` bundles ``permission`` (or tenant_admin)."""
    if has_tenant_admin(grants):
        return True
    return any(
        grant.site_id == site_id and permission_satisfied(permissions_for_role(grant.role_code, stored), permission)
        for grant in grants
    )


def has_permission_at_any_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permission: str,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> bool:
    """True when any grant bundles ``permission`` (or tenant_admin)."""
    if has_tenant_admin(grants):
        return True
    return any(permission_satisfied(permissions_for_role(grant.role_code, stored), permission) for grant in grants)


def assert_permission_at_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permission: str,
    site_id: UUID,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> None:
    """Require ``permission`` at ``site_id``; raise AuthorizationError when denied."""
    if has_permission_at_site(grants, permission=permission, site_id=site_id, stored=stored):
        return
    raise AuthorizationError(
        message="Permission is not granted at this farm/site",
        details={"permission": permission, "site_id": str(site_id)},
    )


def assert_permission_at_any_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permission: str,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> None:
    """Require ``permission`` on at least one grant; raise AuthorizationError when denied."""
    if has_permission_at_any_site(grants, permission=permission, stored=stored):
        return
    raise AuthorizationError(
        message="Permission is not granted",
        details={"permission": permission},
    )


def has_any_permission_at_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permissions: Iterable[str],
    site_id: UUID,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> bool:
    """True when any catalog code in ``permissions`` is granted at ``site_id``."""
    wanted = tuple(permissions)
    return any(
        has_permission_at_site(grants, permission=permission, site_id=site_id, stored=stored) for permission in wanted
    )


def has_any_permission_at_any_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permissions: Iterable[str],
    stored: Mapping[str, frozenset[str]] | None = None,
) -> bool:
    """True when any catalog code in ``permissions`` is granted at some site."""
    wanted = tuple(permissions)
    return any(has_permission_at_any_site(grants, permission=permission, stored=stored) for permission in wanted)


def assert_any_permission_at_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permissions: Iterable[str],
    site_id: UUID,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> None:
    """Require at least one of ``permissions`` at ``site_id``."""
    wanted = tuple(permissions)
    if has_any_permission_at_site(grants, permissions=wanted, site_id=site_id, stored=stored):
        return
    raise AuthorizationError(
        message="Permission is not granted at this farm/site",
        details={"permissions": list(wanted), "site_id": str(site_id)},
    )


def assert_any_permission_at_any_site(
    grants: Iterable[SiteRoleGrant],
    *,
    permissions: Iterable[str],
    stored: Mapping[str, frozenset[str]] | None = None,
) -> None:
    """Require at least one of ``permissions`` on some grant."""
    wanted = tuple(permissions)
    if has_any_permission_at_any_site(grants, permissions=wanted, stored=stored):
        return
    raise AuthorizationError(
        message="Permission is not granted",
        details={"permissions": list(wanted)},
    )
