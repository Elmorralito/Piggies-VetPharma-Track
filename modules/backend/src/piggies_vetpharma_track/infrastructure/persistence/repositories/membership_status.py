"""SQLAlchemy membership gate with optional Redis short-TTL cache."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.ports.membership_status import MembershipGate
from piggies_vetpharma_track.application.ports.session_store import SessionStore
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context


class SqlAlchemyMembershipStatusReader:
    """PK lookup under RLS; Redis cache (when present) avoids a DB hit most requests."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        sessions: SessionStore,
        cache_ttl_seconds: int = 30,
    ) -> None:
        self._session_factory = session_factory
        self._sessions = sessions
        self._cache_ttl = max(5, cache_ttl_seconds)

    def load(self, *, tenant_id: UUID, user_id: UUID) -> MembershipGate | None:
        cached = self._sessions.get_membership_gate(tenant_id=tenant_id, user_id=user_id)
        if cached is not None:
            return cached

        session = self._session_factory()
        try:
            set_tenant_rls_context(session, tenant_id)
            row = session.execute(
                select(AppUser.is_active, Tenant.session_idle_timeout_minutes, Tenant.is_active)
                .join(Tenant, Tenant.id == AppUser.tenant_id)
                .where(AppUser.tenant_id == tenant_id, AppUser.id == user_id)
            ).one_or_none()
            if row is None:
                return None
            user_active, idle_minutes, tenant_active = row
            gate = MembershipGate(
                is_active=bool(user_active) and bool(tenant_active),
                session_idle_timeout_minutes=max(5, min(240, int(idle_minutes))),
            )
            # Never cache is_active=true (deactivate must be visible on the next
            # request even if Redis invalidate/revoke fails). Cache inactive so
            # post-offboard JWT hammering stays cheap.
            if not gate.is_active:
                self._sessions.put_membership_gate(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    gate=gate,
                    ttl_seconds=self._cache_ttl,
                )
            return gate
        finally:
            session.close()
