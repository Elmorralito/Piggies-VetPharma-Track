"""Resolve AuthContext from a bearer token (FR-1.2)."""

from __future__ import annotations

from piggies_vetpharma_track.application.ports.membership_status import MembershipStatusReader
from piggies_vetpharma_track.application.ports.session_store import SessionStore
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import (
    InvalidTokenError,
    MembershipInactiveError,
    SessionIdleTimeoutError,
)
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import JwtAccessTokenService


class ResolveAuthContextHandler:
    """Validate an owned JWT; enforce membership + Redis idle / revoke when configured."""

    def __init__(
        self,
        *,
        tokens: JwtAccessTokenService,
        sessions: SessionStore,
        memberships: MembershipStatusReader,
    ) -> None:
        self._tokens = tokens
        self._sessions = sessions
        self._memberships = memberships

    def handle(self, token: str | None) -> AuthContext:
        """Reject missing tokens; kill deactivated memberships; enforce idle when Redis is on."""
        if token is None or not token.strip():
            raise InvalidTokenError("Missing access token")
        validated = self._tokens.validate_detailed(token.strip())
        context = validated.context

        gate = self._memberships.load(tenant_id=context.tenant_id, user_id=context.user_id)
        if gate is None or not gate.is_active:
            raise MembershipInactiveError()

        # When Redis session enforcement is active, tokens without jti must fail closed
        # so single-session eviction and idle timeout cannot be bypassed.
        if validated.jti is None:
            if self._sessions.is_enforcing():
                raise InvalidTokenError("Token jti is required")
            return context

        # Live tenant policy wins over idle baked into the JWT (H3).
        idle_minutes = gate.session_idle_timeout_minutes
        idle_minutes = max(1, min(idle_minutes, self._tokens.expire_minutes))
        ok = self._sessions.touch(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            jti=validated.jti,
            idle_seconds=idle_minutes * 60,
        )
        if not ok:
            raise SessionIdleTimeoutError()
        return context
