"""What a caller may do with Insights, from live grants (never the JWT ``role_codes``)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.permissions import (
    permission_satisfied,
    permissions_for_role,
)


def holds_permission(
    grants: Iterable[SiteRoleGrant],
    permission: str,
    *,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> bool:
    """True when any grant bundles ``permission``. A tenant admin holds every Insights permission."""
    materialised = tuple(grants)
    if has_tenant_admin(materialised):
        return True
    return any(
        permission_satisfied(permissions_for_role(grant.role_code, stored), permission) for grant in materialised
    )
