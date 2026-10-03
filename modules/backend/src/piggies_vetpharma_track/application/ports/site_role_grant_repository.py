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

    def list_users_with_role_at_site(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        role_code: str,
    ) -> tuple[tuple[UUID, str, str], ...]:
        """Return ``(user_id, email, display_name)`` for holders of ``role_code`` at site."""

    def tenant_has_admin(self, *, tenant_id: UUID) -> bool:
        """Return True when any user in the tenant holds tenant_admin."""

    def stored_permissions(self, *, tenant_id: UUID) -> dict[str, frozenset[str]]:
        """Permission codes stored on each role code. Empty when none are stored."""

    def list_role_definitions(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[tuple[str, str, bool, frozenset[str]], ...]:
        """Return ``(code, name, is_system, stored permissions)`` for every role."""

    def create_role(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        permissions: frozenset[str],
    ) -> None:
        """Insert a non-system role and its permission rows."""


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
