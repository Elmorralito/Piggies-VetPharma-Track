"""Auth context and issued-token value objects for FR-1.2 / FR-1.4."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SiteRoleGrant:
    """A role code authorized at one farm/site (physical ``site`` node)."""

    role_code: str
    site_id: UUID


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Caller identity injected after a signed JWT is validated.

    ``role_codes`` is display-only (distinct codes derived from grants). Never
    authorize from ``role_codes`` alone — use live ``site_role_grants`` via
    ``assert_has_role_at_site`` / approval / dispatch helpers (FR-1.4).
    Application authorization handlers reload grants from persistence so JWT
    claim staleness cannot widen access.
    """

    tenant_id: UUID
    user_id: UUID
    email: str
    role_codes: tuple[str, ...]
    site_role_grants: tuple[SiteRoleGrant, ...] = ()
    jti: UUID | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class IssuedAccessToken:
    """Opaque access token plus metadata returned to the API boundary."""

    access_token: str
    token_type: str
    expires_in_seconds: int
    context: AuthContext
    jti: UUID | None = None
    idle_timeout_minutes: int | None = None
