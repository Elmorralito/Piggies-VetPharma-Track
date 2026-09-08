"""Port for loading credential-bearing users during login."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant


@dataclass(frozen=True, slots=True)
class AuthenticatedUserRecord:
    """Persistence projection needed to authenticate and issue a token."""

    tenant_id: UUID
    user_id: UUID
    email: str
    password_hash: str
    role_codes: tuple[str, ...]
    site_role_grants: tuple[SiteRoleGrant, ...]
    is_tenant_active: bool


class UserAuthRepository(Protocol):
    """Look up a user by tenant slug and email for credential verification."""

    def find_by_tenant_slug_and_email(
        self,
        *,
        tenant_slug: str,
        email: str,
    ) -> AuthenticatedUserRecord | None:
        """Return the user when the tenant slug and email match; else None."""
