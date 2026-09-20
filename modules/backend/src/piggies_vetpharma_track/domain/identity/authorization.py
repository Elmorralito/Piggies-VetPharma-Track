"""Farm/site-scoped role authorization (FR-1.4).

``AuthContext.role_codes`` is display-only. Authorization decisions MUST use
site-scoped grants via these helpers (fresh grants from persistence when called
from application handlers).
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_LEDGER_WRITER,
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


def assert_can_dispatch_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Gate replenishment dispatch at a farm/site."""
    assert_has_role_at_site(grants, role_code=ROLE_DISPATCH, site_id=site_id)


def assert_can_write_ledger_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Gate consume / transfer / count ledger writes at a farm/site (NFR-4.3)."""
    assert_has_role_at_site(grants, role_code=ROLE_LEDGER_WRITER, site_id=site_id)


def assert_can_manage_vfd_at_site(grants: Iterable[SiteRoleGrant], *, site_id: UUID) -> None:
    """Gate VFD issue / revoke at a farm/site (veterinarian grant required)."""
    assert_has_role_at_site(grants, role_code=ROLE_VETERINARIAN, site_id=site_id)
