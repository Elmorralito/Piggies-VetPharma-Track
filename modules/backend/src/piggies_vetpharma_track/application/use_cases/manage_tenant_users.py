"""Tenant-admin user directory use cases."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.session_store import SessionStore
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.tenant_user_repository import (
    CreateTenantUserRequest,
    TenantUserRecord,
    TenantUserRepository,
    UpdateTenantUserRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin, has_tenant_admin
from piggies_vetpharma_track.domain.identity.display_name import display_name_from_email
from piggies_vetpharma_track.domain.identity.errors import (
    CannotDeactivateLastAdminError,
    CannotDeactivateSelfError,
    SessionRevokeFailedError,
)


def _require_tenant_admin(grants: SiteRoleGrantRepository, context: AuthContext) -> None:
    live = grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
    assert_is_tenant_admin(live)


def provisional_display_name(email: str) -> str:
    """Placeholder the invitee does not keep; replaced from IdP on first login."""
    return display_name_from_email(email)


@dataclass(frozen=True, slots=True)
class ListTenantUsersCommand:
    """List users in the caller's tenant."""


class ListTenantUsersHandler:
    """Return the tenant user directory for a tenant_admin caller."""

    def __init__(
        self,
        *,
        users: TenantUserRepository,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._users = users
        self._grants = grants

    def handle(self, context: AuthContext, command: ListTenantUsersCommand) -> tuple[TenantUserRecord, ...]:
        """function handle."""
        del command
        _require_tenant_admin(self._grants, context)
        return self._users.list_users(tenant_id=context.tenant_id)


@dataclass(frozen=True, slots=True)
class CreateTenantUserCommand:
    """Invite a user into the caller's tenant."""

    email: str
    admin_label: str
    password: str | None = None
    send_platform_invite: bool = True


class CreateTenantUserHandler:
    """Create app_user first; enqueue platform Cognito invite via outbox when requested."""

    def __init__(
        self,
        *,
        users: TenantUserRepository,
        grants: SiteRoleGrantRepository,
        passwords: PasswordHasher,
        uow: UnitOfWork,
    ) -> None:
        self._users = users
        self._grants = grants
        self._passwords = passwords
        self._uow = uow

    def handle(self, context: AuthContext, command: CreateTenantUserCommand) -> TenantUserRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        email = command.email.strip()
        try:
            record = self._users.create_user(
                tenant_id=context.tenant_id,
                request=CreateTenantUserRequest(
                    email=email,
                    admin_label=command.admin_label.strip(),
                    display_name=provisional_display_name(email),
                    display_name_provisional=True,
                    password_hash=self._passwords.hash(command.password or secrets.token_urlsafe(32)),
                    send_platform_invite=command.send_platform_invite,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


@dataclass(frozen=True, slots=True)
class UpdateTenantUserCommand:
    """Update admin label and/or LAN password — not the invitee's display name."""

    user_id: UUID
    admin_label: str | None = None
    password: str | None = None


class UpdateTenantUserHandler:
    """Update admin-managed fields; requires tenant_admin."""

    def __init__(
        self,
        *,
        users: TenantUserRepository,
        grants: SiteRoleGrantRepository,
        passwords: PasswordHasher,
        uow: UnitOfWork,
    ) -> None:
        self._users = users
        self._grants = grants
        self._passwords = passwords
        self._uow = uow

    def handle(self, context: AuthContext, command: UpdateTenantUserCommand) -> TenantUserRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        password_hash = self._passwords.hash(command.password) if command.password is not None else None
        try:
            record = self._users.update_user(
                tenant_id=context.tenant_id,
                user_id=command.user_id,
                request=UpdateTenantUserRequest(
                    admin_label=command.admin_label,
                    password_hash=password_hash,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


@dataclass(frozen=True, slots=True)
class DeactivateTenantUserCommand:
    """Soft-deactivate a membership in the caller's tenant (irreversible in-app)."""

    user_id: UUID


class DeactivateTenantUserHandler:
    """Retire a user without hard-delete; blocks self and last-admin cases."""

    def __init__(
        self,
        *,
        users: TenantUserRepository,
        grants: SiteRoleGrantRepository,
        sessions: SessionStore,
        uow: UnitOfWork,
        jwt_expire_minutes: int,
    ) -> None:
        self._users = users
        self._grants = grants
        self._sessions = sessions
        self._uow = uow
        self._jwt_expire_minutes = jwt_expire_minutes

    def handle(self, context: AuthContext, command: DeactivateTenantUserCommand) -> TenantUserRecord:
        """Soft-deactivate then fail-closed revoke; retries re-attempt revoke."""
        _require_tenant_admin(self._grants, context)
        if command.user_id == context.user_id:
            raise CannotDeactivateSelfError(details={"user_id": str(command.user_id)})

        target = self._users.get_user(tenant_id=context.tenant_id, user_id=command.user_id)
        if (
            target.is_active
            and has_tenant_admin(target.site_role_grants)
            and self._users.count_other_active_tenant_admins(
                tenant_id=context.tenant_id,
                exclude_user_id=command.user_id,
            )
            < 1
        ):
            raise CannotDeactivateLastAdminError(details={"user_id": str(command.user_id)})

        record = target
        if target.is_active:
            try:
                record = self._users.deactivate_user(
                    tenant_id=context.tenant_id,
                    user_id=command.user_id,
                )
                self._uow.commit()
            except Exception:
                self._uow.rollback()
                raise

        # Drop gate cache before revoke so JWT resolve cannot serve a stale
        # is_active=true entry if Redis revoke fails and returns 503.
        self._sessions.invalidate_membership_gate(
            tenant_id=context.tenant_id,
            user_id=command.user_id,
        )
        # Always revoke (incl. already-inactive retry after prior Redis failure).
        try:
            self._sessions.revoke_user(
                tenant_id=context.tenant_id,
                user_id=command.user_id,
                absolute_seconds=self._jwt_expire_minutes * 60,
            )
        except Exception as exc:
            raise SessionRevokeFailedError(
                details={"user_id": str(command.user_id), "cause": type(exc).__name__},
            ) from exc
        return record
