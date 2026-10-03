"""SQLAlchemy adapter for site-scoped role grants."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN
from piggies_vetpharma_track.infrastructure.persistence.models.identity import (
    AppUser,
    Role,
    RolePermission,
    UserRole,
)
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

    def stored_permissions(self, *, tenant_id: UUID) -> dict[str, frozenset[str]]:
        """Return permission codes stored for each role code in the tenant."""
        statement = (
            select(Role.code, RolePermission.permission_code)
            .join(
                RolePermission,
                (RolePermission.tenant_id == Role.tenant_id) & (RolePermission.role_id == Role.id),
            )
            .where(Role.tenant_id == tenant_id)
        )
        grouped: dict[str, set[str]] = {}
        for role_code, permission_code in self._session.execute(statement):
            grouped.setdefault(role_code, set()).add(permission_code)
        return {code: frozenset(permissions) for code, permissions in grouped.items()}

    def list_role_definitions(self, *, tenant_id: UUID) -> tuple[tuple[str, str, bool, frozenset[str]], ...]:
        """Return ``(code, name, is_system, stored permissions)`` for every role."""
        roles = self._session.execute(
            select(Role).where(Role.tenant_id == tenant_id).order_by(Role.is_system.desc(), Role.name.asc()),
        ).scalars()
        stored = self.stored_permissions(tenant_id=tenant_id)
        return tuple((role.code, role.name, role.is_system, stored.get(role.code, frozenset())) for role in roles)

    def create_role(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        permissions: frozenset[str],
    ) -> None:
        """Insert a non-system role and its permission rows."""
        role = Role(tenant_id=tenant_id, code=code, name=name, is_system=False)
        self._session.add(role)
        self._session.flush()
        for permission in sorted(permissions):
            self._session.add(
                RolePermission(tenant_id=tenant_id, role_id=role.id, permission_code=permission),
            )
        self._session.flush()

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
