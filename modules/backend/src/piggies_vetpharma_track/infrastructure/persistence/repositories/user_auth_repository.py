"""SQLAlchemy adapter that loads users for owned credential authentication."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.user_auth_repository import AuthenticatedUserRecord
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, UserRole
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant


class SqlAlchemyUserAuthRepository:
    """Look up a tenant-scoped user and role codes for login."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def find_by_tenant_slug_and_email(
        self,
        *,
        tenant_slug: str,
        email: str,
    ) -> AuthenticatedUserRecord | None:
        """Match tenant slug + case-insensitive email; include role codes."""
        statement = (
            select(AppUser, Tenant.is_active)
            .join(Tenant, Tenant.id == AppUser.tenant_id)
            .where(
                Tenant.slug == tenant_slug,
                func.lower(AppUser.email) == func.lower(email),
            )
            .options(
                selectinload(AppUser.role_assignments).selectinload(UserRole.role),
            )
        )
        row = self._session.execute(statement).one_or_none()
        if row is None:
            return None

        user, is_tenant_active = row
        role_codes = tuple(
            sorted({assignment.role.code for assignment in user.role_assignments}),
        )
        return AuthenticatedUserRecord(
            tenant_id=user.tenant_id,
            user_id=user.id,
            email=user.email,
            password_hash=user.password_hash,
            role_codes=role_codes,
            is_tenant_active=bool(is_tenant_active),
        )
