"""Resolve AuthContext from a bearer token (FR-1.2)."""

from __future__ import annotations

from piggies_vetpharma_track.application.ports.token_service import AccessTokenService
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import InvalidTokenError


class ResolveAuthContextHandler:
    """Validate an owned JWT and return the embedded tenant/user/role context."""

    def __init__(self, *, tokens: AccessTokenService) -> None:
        self._tokens = tokens

    def handle(self, token: str | None) -> AuthContext:
        """Reject missing tokens; delegate signature/expiry checks to the port."""
        if token is None or not token.strip():
            raise InvalidTokenError("Missing access token")
        return self._tokens.validate(token.strip())
