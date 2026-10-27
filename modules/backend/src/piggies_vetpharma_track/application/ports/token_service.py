"""Port for issuing and validating owned access tokens."""

from __future__ import annotations

from typing import Protocol

from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, IssuedAccessToken


class AccessTokenService(Protocol):
    """Issue and validate signed JWTs without an external IdP."""

    def issue(
        self,
        context: AuthContext,
        *,
        idle_timeout_minutes: int | None = None,
    ) -> IssuedAccessToken:
        """Sign a JWT that embeds tenant, user, email, and role context."""

    def validate(self, token: str) -> AuthContext:
        """Validate signature and expiry; return the embedded auth context."""
