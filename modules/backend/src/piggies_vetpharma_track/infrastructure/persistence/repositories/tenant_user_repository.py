"""SQLAlchemy adapter for tenant-admin user directory."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.tenant_user_repository import (
    CreateTenantUserRequest,
    TenantUserRecord,
    UpdateTenantUserRequest,
)
from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import DuplicateUserEmailError, UserNotFoundError
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, UserRole
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox


def _to_record(user: AppUser) -> TenantUserRecord:
    grants = tuple(
        sorted(
            (
                SiteRoleGrant(role_code=assignment.role.code, site_id=assignment.site_id)
                for assignment in user.role_assignments
                if assignment.role is not None
            ),
            key=lambda grant: (grant.role_code, str(grant.site_id)),
        ),
    )
    return TenantUserRecord(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        site_role_grants=grants,
    )


class SqlAlchemyTenantUserRepository:
    """Load and mutate tenant users under RLS."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _load(self, *, tenant_id: UUID, user_id: UUID) -> AppUser:
        statement = (
            select(AppUser)
            .where(AppUser.tenant_id == tenant_id, AppUser.id == user_id)
            .options(selectinload(AppUser.role_assignments).selectinload(UserRole.role))
        )
        user = self._session.execute(statement).scalar_one_or_none()
        if user is None:
            raise UserNotFoundError(details={"user_id": str(user_id)})
        return user

    def list_users(self, *, tenant_id: UUID) -> tuple[TenantUserRecord, ...]:
        """function list_users."""
        statement = (
            select(AppUser)
            .where(AppUser.tenant_id == tenant_id)
            .options(selectinload(AppUser.role_assignments).selectinload(UserRole.role))
            .order_by(func.lower(AppUser.email))
        )
        rows = self._session.execute(statement).scalars().all()
        return tuple(_to_record(user) for user in rows)

    def get_user(self, *, tenant_id: UUID, user_id: UUID) -> TenantUserRecord:
        """function get_user."""
        return _to_record(self._load(tenant_id=tenant_id, user_id=user_id))

    def create_user(
        self,
        *,
        tenant_id: UUID,
        request: CreateTenantUserRequest,
    ) -> TenantUserRecord:
        """function create_user."""
        user_id = uuid.uuid4()
        user = AppUser(
            tenant_id=tenant_id,
            id=user_id,
            email=request.email.strip(),
            display_name=request.display_name.strip(),
            password_hash=request.password_hash,
        )
        self._session.add(user)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateUserEmailError(details={"email": request.email}) from exc
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="identity.user_created",
            aggregate_type="app_user",
            aggregate_id=user_id,
            payload={
                "user_id": str(user_id),
                "email": user.email,
            },
        )
        return TenantUserRecord(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            site_role_grants=(),
        )

    def update_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        request: UpdateTenantUserRequest,
    ) -> TenantUserRecord:
        """function update_user."""
        user = self._load(tenant_id=tenant_id, user_id=user_id)
        if request.display_name is not None:
            user.display_name = request.display_name.strip()
        if request.password_hash is not None:
            user.password_hash = request.password_hash
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="identity.user_updated",
            aggregate_type="app_user",
            aggregate_id=user_id,
            payload={
                "user_id": str(user_id),
                "display_name_changed": request.display_name is not None,
                "password_changed": request.password_hash is not None,
            },
        )
        return _to_record(user)
