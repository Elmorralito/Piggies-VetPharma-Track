"""SQLAlchemy adapter for site-scoped role grants."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import KNOWN_ROLE_CODES, ROLE_TENANT_ADMIN
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, Role, UserRole
from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox


class SqlAlchemySiteRoleGrantRepository:
    """Load and assign farm/site role grants from PostgreSQL."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> tuple[SiteRoleGrant, ...]:
        """Return live grants for authorization (not JWT claims)."""
        statement = (
            select(UserRole)
            .where(UserRole.tenant_id == tenant_id, UserRole.user_id == user_id)
            .options(selectinload(UserRole.role))
        )
        rows = self._session.execute(statement).scalars().all()
        grants = tuple(
            sorted(
                (SiteRoleGrant(role_code=row.role.code, site_id=row.site_id) for row in rows),
                key=lambda grant: (grant.role_code, str(grant.site_id)),
            ),
        )
        return grants

    def list_users_with_role_at_site(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        role_code: str,
    ) -> tuple[tuple[UUID, str, str], ...]:
        """Return users holding ``role_code`` at the site (id, email, display_name)."""
        statement = (
            select(AppUser.id, AppUser.email, AppUser.display_name)
            .join(
                UserRole,
                (UserRole.tenant_id == AppUser.tenant_id) & (UserRole.user_id == AppUser.id),
            )
            .join(Role, (Role.tenant_id == UserRole.tenant_id) & (Role.id == UserRole.role_id))
            .where(
                AppUser.tenant_id == tenant_id,
                UserRole.site_id == site_id,
                Role.code == role_code,
            )
            .order_by(AppUser.display_name.asc(), AppUser.email.asc())
        )
        rows = self._session.execute(statement).all()
        return tuple((user_id, email, display_name) for user_id, email, display_name in rows)

    def tenant_has_admin(self, *, tenant_id: UUID) -> bool:
        """Return True when any live tenant_admin grant exists for the tenant."""
        exists_statement = (
            select(UserRole.user_id)
            .join(Role, (Role.tenant_id == UserRole.tenant_id) & (Role.id == UserRole.role_id))
            .where(UserRole.tenant_id == tenant_id, Role.code == ROLE_TENANT_ADMIN)
            .limit(1)
        )
        return self._session.execute(exists_statement).scalar_one_or_none() is not None

    def assign(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        role_code: str,
        site_id: UUID,
    ) -> SiteRoleGrant:
        """Insert a site-scoped assignment; idempotent for the same key."""
        normalized = role_code.strip()
        if normalized not in KNOWN_ROLE_CODES:
            raise AuthorizationError(
                message="Unknown role code",
                details={"role_code": role_code},
            )
        user = self._session.get(AppUser, (tenant_id, user_id))
        if user is None:
            raise AuthorizationError(
                message="User not found in tenant",
                details={"user_id": str(user_id)},
            )
        site = self._session.get(Site, (tenant_id, site_id))
        if site is None:
            raise AuthorizationError(
                message="Site not found in tenant",
                details={"site_id": str(site_id)},
            )
        role = self._session.execute(
            select(Role).where(Role.tenant_id == tenant_id, Role.code == normalized),
        ).scalar_one_or_none()
        if role is None:
            raise AuthorizationError(
                message="Role is not provisioned for tenant",
                details={"role_code": normalized},
            )

        existing = self._session.get(UserRole, (tenant_id, user_id, role.id, site_id))
        if existing is None:
            self._session.add(
                UserRole(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    role_id=role.id,
                    site_id=site_id,
                ),
            )
            # Flush only — HTTP IdempotencyGate (or caller UoW) commits the transaction.
            self._session.flush()
            emit_outbox(
                self._session,
                tenant_id=tenant_id,
                event_type="identity.site_role_granted",
                aggregate_type="user_role",
                aggregate_id=user_id,
                payload={
                    "user_id": str(user_id),
                    "role_code": normalized,
                    "site_id": str(site_id),
                },
            )
        return SiteRoleGrant(role_code=normalized, site_id=site_id)
