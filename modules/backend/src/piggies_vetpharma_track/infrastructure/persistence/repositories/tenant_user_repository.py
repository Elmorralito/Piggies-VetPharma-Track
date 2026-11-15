"""SQLAlchemy adapter for tenant-admin user directory."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.tenant_user_repository import (
    CreateTenantUserRequest,
    TenantUserRecord,
    UpdateOwnProfileRequest,
    UpdateTenantUserRequest,
)
from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.display_name import is_usable_display_name
from piggies_vetpharma_track.domain.identity.errors import DuplicateUserEmailError, UserNotFoundError
from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, Role, UserRole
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
        admin_label=user.admin_label,
        display_name=user.display_name,
        display_name_provisional=bool(user.display_name_provisional),
        is_active=bool(user.is_active),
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

    def count_other_active_tenant_admins(
        self,
        *,
        tenant_id: UUID,
        exclude_user_id: UUID,
    ) -> int:
        """SQL count of other active tenant_admin memberships (avoids loading the directory)."""
        count = self._session.execute(
            select(func.count(func.distinct(AppUser.id)))
            .select_from(AppUser)
            .join(UserRole, (UserRole.tenant_id == AppUser.tenant_id) & (UserRole.user_id == AppUser.id))
            .join(Role, (Role.tenant_id == UserRole.tenant_id) & (Role.id == UserRole.role_id))
            .where(
                AppUser.tenant_id == tenant_id,
                AppUser.id != exclude_user_id,
                AppUser.is_active.is_(True),
                Role.code == ROLE_TENANT_ADMIN,
            )
        ).scalar_one()
        return int(count or 0)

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
            admin_label=request.admin_label.strip(),
            display_name=request.display_name.strip(),
            display_name_provisional=request.display_name_provisional,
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
                "admin_label": user.admin_label,
                "send_platform_invite": request.send_platform_invite,
            },
        )
        return _to_record(user)

    def update_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        request: UpdateTenantUserRequest,
    ) -> TenantUserRecord:
        """function update_user."""
        user = self._load(tenant_id=tenant_id, user_id=user_id)
        if request.admin_label is not None:
            user.admin_label = request.admin_label.strip()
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
                "admin_label_changed": request.admin_label is not None,
                "password_changed": request.password_hash is not None,
            },
        )
        return _to_record(user)

    def get_password_hash(self, *, tenant_id: UUID, user_id: UUID) -> str:
        """Return the local password hash for credential verification."""
        return self._load(tenant_id=tenant_id, user_id=user_id).password_hash

    def update_own_profile(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        request: UpdateOwnProfileRequest,
    ) -> TenantUserRecord:
        """Persist self-service display name and/or local password hash."""
        user = self._load(tenant_id=tenant_id, user_id=user_id)
        if request.display_name is not None:
            user.display_name = request.display_name.strip()[:255]
            user.display_name_provisional = False
        if request.password_hash is not None:
            user.password_hash = request.password_hash
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="identity.profile_updated",
            aggregate_type="app_user",
            aggregate_id=user_id,
            payload={
                "user_id": str(user_id),
                "display_name_changed": request.display_name is not None,
                "password_changed": request.password_hash is not None,
            },
        )
        return _to_record(user)

    def deactivate_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> TenantUserRecord:
        """Soft-deactivate; idempotent when already inactive.

        Role grants are retained for audit. Live access is denied by the
        membership ``is_active`` gate on every authenticated request.
        """
        user = self._load(tenant_id=tenant_id, user_id=user_id)
        if not user.is_active:
            return _to_record(user)
        user.is_active = False
        if user.deleted_at is None:
            user.deleted_at = datetime.now(tz=UTC)
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="identity.user_deactivated",
            aggregate_type="app_user",
            aggregate_id=user_id,
            payload={"user_id": str(user_id), "email": user.email},
        )
        return _to_record(user)

    def adopt_idp_display_name(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        display_name: str,
    ) -> bool:
        """Adopt a usable IdP profile name while provisional or stuck on a subject label."""
        name = display_name.strip()
        if not name or not is_usable_display_name(name):
            return False
        user = self._load(tenant_id=tenant_id, user_id=user_id)
        if not user.display_name_provisional and is_usable_display_name(user.display_name):
            return False
        user.display_name = name[:255]
        user.display_name_provisional = False
        self._session.flush()
        return True
