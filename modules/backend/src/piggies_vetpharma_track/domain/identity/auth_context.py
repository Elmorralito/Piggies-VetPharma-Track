"""Auth context and issued-token value objects for FR-1.2."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Caller identity injected after a signed JWT is validated.

    Farm/site scope is deferred to FR-1.4; role codes are tenant-scoped only.
    """

    tenant_id: UUID
    user_id: UUID
    email: str
    role_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IssuedAccessToken:
    """Opaque access token plus metadata returned to the API boundary."""

    access_token: str
    token_type: str
    expires_in_seconds: int
    context: AuthContext
