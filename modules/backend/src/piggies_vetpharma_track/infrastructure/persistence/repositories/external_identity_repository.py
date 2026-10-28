"""SQLAlchemy adapter for tenant-scoped external identity bindings."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.external_identity_repository import (
    BoundExternalAccount,
    EmailAccount,
    ExternalIdentityConflictError,
    NewExternalIdentity,
)
from piggies_vetpharma_track.application.ports.user_auth_repository import AuthenticatedUserRecord
from piggies_vetpharma_track.infrastructure.persistence.models.identity import (
    AppUser,
    ExternalIdentity,
    UserRole,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.user_auth_repository import (
    authenticated_user_record,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context


class SqlAlchemyExternalIdentityRepository:
    """Resolve tenant slug before RLS, then read or insert bindings for that tenant only."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def find_by_tenant_slug_and_email(
        self,
        *,
        tenant_slug: str,
        email: str,
    ) -> AuthenticatedUserRecord | None:
        """Match tenant slug + case-insensitive email."""
        tenant = self._tenant(tenant_slug)
        if tenant is None:
            return None
        statement = (
            select(AppUser, Tenant.is_active)
            .join(Tenant, Tenant.id == AppUser.tenant_id)
            .where(
                AppUser.tenant_id == tenant.id,
                func.lower(AppUser.email) == func.lower(email),
            )
            .options(selectinload(AppUser.role_assignments).selectinload(UserRole.role))
        )
        row = self._session.execute(statement).one_or_none()
        if row is None:
            return None
        user, is_tenant_active = row
        return authenticated_user_record(user, is_tenant_active=bool(is_tenant_active))

    def list_bound_accounts(
        self,
        *,
        provider: str,
        issuer: str,
        subject: str,
    ) -> tuple[BoundExternalAccount, ...]:
        """Load every tenant linked to this account before RLS narrows the session."""
        rows = (
            self._session.execute(
                select(AppUser, Tenant.slug, Tenant.name, Tenant.is_active)
                .join(Tenant, Tenant.id == AppUser.tenant_id)
                .join(
                    ExternalIdentity,
                    (ExternalIdentity.tenant_id == AppUser.tenant_id) & (ExternalIdentity.user_id == AppUser.id),
                )
                .where(
                    ExternalIdentity.provider == provider,
                    ExternalIdentity.issuer == issuer,
                    ExternalIdentity.subject == subject,
                )
                .options(selectinload(AppUser.role_assignments).selectinload(UserRole.role))
                .order_by(Tenant.slug),
            )
            .unique()
            .all()
        )
        return tuple(
            BoundExternalAccount(
                user=authenticated_user_record(user, is_tenant_active=bool(is_active)),
                tenant_slug=slug,
                tenant_name=name,
            )
            for user, slug, name, is_active in rows
        )

    def list_email_accounts(self, *, email: str, provider: str) -> tuple[EmailAccount, ...]:
        """Load email matches and this provider's subject before RLS narrows the session."""
        rows = (
            self._session.execute(
                select(AppUser, Tenant.slug, Tenant.name, Tenant.is_active, ExternalIdentity.subject)
                .join(Tenant, Tenant.id == AppUser.tenant_id)
                .outerjoin(
                    ExternalIdentity,
                    (ExternalIdentity.tenant_id == AppUser.tenant_id)
                    & (ExternalIdentity.user_id == AppUser.id)
                    & (ExternalIdentity.provider == provider),
                )
                .where(func.lower(AppUser.email) == func.lower(email))
                .options(selectinload(AppUser.role_assignments).selectinload(UserRole.role))
                .order_by(Tenant.slug),
            )
            .unique()
            .all()
        )
        return tuple(
            EmailAccount(
                user=authenticated_user_record(user, is_tenant_active=bool(is_active)),
                tenant_slug=slug,
                tenant_name=name,
                provider_subject=subject if isinstance(subject, str) else None,
            )
            for user, slug, name, is_active, subject in rows
        )

    def user_provider_subject(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        provider: str,
    ) -> str | None:
        """Return the subject already stored for this user and provider."""
        set_tenant_rls_context(self._session, tenant_id)
        subject = self._session.execute(
            select(ExternalIdentity.subject).where(
                ExternalIdentity.tenant_id == tenant_id,
                ExternalIdentity.user_id == user_id,
                ExternalIdentity.provider == provider,
            ),
        ).scalar_one_or_none()
        return subject if isinstance(subject, str) else None

    def list_providers_for_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> frozenset[str]:
        """Return distinct provider codes linked to this user."""
        set_tenant_rls_context(self._session, tenant_id)
        rows = (
            self._session.execute(
                select(ExternalIdentity.provider).where(
                    ExternalIdentity.tenant_id == tenant_id,
                    ExternalIdentity.user_id == user_id,
                ),
            )
            .scalars()
            .all()
        )
        return frozenset(str(provider) for provider in rows)

    def link(self, identity: NewExternalIdentity) -> None:
        """Insert the binding. A unique collision becomes ExternalIdentityConflictError."""
        set_tenant_rls_context(self._session, identity.tenant_id)
        self._session.add(
            ExternalIdentity(
                tenant_id=identity.tenant_id,
                user_id=identity.user_id,
                provider=identity.provider,
                issuer=identity.issuer,
                subject=identity.subject,
                email_at_link=identity.email_at_link,
            ),
        )
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ExternalIdentityConflictError() from exc

    def _tenant(self, tenant_slug: str) -> Tenant | None:
        tenant = self._session.execute(select(Tenant).where(Tenant.slug == tenant_slug)).scalar_one_or_none()
        if tenant is None:
            return None
        set_tenant_rls_context(self._session, tenant.id)
        return tenant
