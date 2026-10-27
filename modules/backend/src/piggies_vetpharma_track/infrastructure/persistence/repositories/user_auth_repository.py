"""SQLAlchemy adapter that loads users for owned credential authentication."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.user_auth_repository import (
    AuthenticatedUserRecord,
    TenantCredential,
)
from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, UserRole
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context


class SqlAlchemyUserAuthRepository:
    """Look up a tenant-scoped user, role codes, and site grants for login."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def find_by_tenant_slug_and_email(
        self,
        *,
        tenant_slug: str,
        email: str,
    ) -> AuthenticatedUserRecord | None:
        """Match tenant slug + case-insensitive email; include site-scoped roles.

        Resolves ``tenant`` first (no RLS on that table), then binds the session
        tenant GUC so ``app_user`` / role reads respect NFR-4.1 RLS.
        """
        tenant = self._session.execute(select(Tenant).where(Tenant.slug == tenant_slug)).scalar_one_or_none()
        if tenant is None:
            return None

        set_tenant_rls_context(self._session, tenant.id)

        statement = (
            select(AppUser, Tenant.is_active)
            .join(Tenant, Tenant.id == AppUser.tenant_id)
            .where(
                AppUser.tenant_id == tenant.id,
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
        return authenticated_user_record(user, is_tenant_active=bool(is_tenant_active))

    def list_credentials_by_email(self, *, email: str) -> tuple[TenantCredential, ...]:
        """Load every tenant for this email before RLS hides the other tenants."""
        rows = (
            self._session.execute(
                select(AppUser, Tenant.slug, Tenant.name, Tenant.is_active)
                .join(Tenant, Tenant.id == AppUser.tenant_id)
                .where(func.lower(AppUser.email) == func.lower(email))
                .options(selectinload(AppUser.role_assignments).selectinload(UserRole.role))
                .order_by(Tenant.slug),
            )
            .unique()
            .all()
        )
        return tuple(
            TenantCredential(
                user=authenticated_user_record(user, is_tenant_active=bool(is_active)),
                tenant_slug=slug,
                tenant_name=name,
            )
            for user, slug, name, is_active in rows
        )


def authenticated_user_record(user: AppUser, *, is_tenant_active: bool) -> AuthenticatedUserRecord:
    """Project a loaded user and site grants into the login record."""
    grants = tuple(
        sorted(
            (
                SiteRoleGrant(role_code=assignment.role.code, site_id=assignment.site_id)
                for assignment in user.role_assignments
            ),
            key=lambda grant: (grant.role_code, str(grant.site_id)),
        ),
    )
    role_codes = tuple(sorted({grant.role_code for grant in grants}))
    # Eligible for a session only when both the tenant and the membership are active.
    return AuthenticatedUserRecord(
        tenant_id=user.tenant_id,
        user_id=user.id,
        email=user.email,
        password_hash=user.password_hash,
        role_codes=role_codes,
        site_role_grants=grants,
        is_tenant_active=is_tenant_active and bool(user.is_active),
    )
