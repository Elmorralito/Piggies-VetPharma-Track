"""Port for issuing and validating owned access tokens."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, IssuedAccessToken


@dataclass(frozen=True, slots=True)
class ValidatedAccessToken:
    """JWT validation result including session identifiers for idle tracking."""

    context: AuthContext
    jti: UUID | None
    idle_timeout_minutes: int | None


class AccessTokenService(Protocol):
    """Issue and validate signed JWTs without an external IdP."""

    @property
    def expire_minutes(self) -> int:
        """Absolute JWT lifetime ceiling (minutes)."""

    def issue(
        self,
        context: AuthContext,
        *,
        idle_timeout_minutes: int | None = None,
    ) -> IssuedAccessToken:
        """Sign a JWT that embeds tenant, user, email, and role context."""

    def validate(self, token: str) -> AuthContext:
        """Validate signature and expiry; return the embedded auth context."""

    def validate_detailed(self, token: str) -> ValidatedAccessToken:
        """Validate signature and expiry; return context plus session identifiers."""
