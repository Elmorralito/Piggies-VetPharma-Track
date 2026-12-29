"""Port for Redis-backed sliding session activity (idle timeout)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.membership_status import MembershipGate


class SessionStore(Protocol):
    """Track live JWT sessions for idle timeout and revoke-on-deactivate."""

    def create(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
        idle_seconds: int,
        absolute_seconds: int,
        max_concurrent: int,
    ) -> None:
        """Register a new session; drop oldest when over the concurrent cap."""

    def touch(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
        idle_seconds: int,
    ) -> bool:
        """Refresh idle TTL. Return False when idle-expired, missing, or revoked."""

    def revoke_session(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
    ) -> None:
        """Invalidate a single session (explicit logout)."""

    def revoke_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        absolute_seconds: int,
    ) -> None:
        """Invalidate all sessions for a user until absolute JWT life ends."""

    def get_membership_gate(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> MembershipGate | None:
        """Short-TTL cache of is_active + idle policy; None = miss."""

    def put_membership_gate(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        gate: MembershipGate,
        ttl_seconds: int,
    ) -> None:
        """Cache membership gate (best-effort)."""

    def invalidate_membership_gate(self, *, tenant_id: UUID, user_id: UUID) -> None:
        """Drop cached gate after deactivate / idle policy change."""

    def invalidate_tenant_idle_policy(self, *, tenant_id: UUID) -> None:
        """Drop idle-related membership caches for a tenant (settings change)."""

    def ping(self) -> bool:
        """True when the backing store is reachable (Null always True)."""

    def is_enforcing(self) -> bool:
        """True when idle/revoke are backed by Redis (not a no-op store)."""
