"""Port for loading authoritative site-scoped role grants."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant


class SiteRoleGrantRepository(Protocol):
    """Read live farm/site role grants for authorization decisions."""

    def list_for_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> tuple[SiteRoleGrant, ...]:
        """Return current grants for the user within the tenant."""


class SiteRoleGrantWriter(Protocol):
    """Persist a site-scoped role assignment (bootstrap / admin)."""

    def assign(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        role_code: str,
        site_id: UUID,
    ) -> SiteRoleGrant:
        """Create or return the grant for ``role_code`` at ``site_id``."""
