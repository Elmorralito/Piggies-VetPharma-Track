"""Tenant-admin user directory use cases."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.tenant_user_repository import (
    CreateTenantUserRequest,
    TenantUserRecord,
    TenantUserRepository,
    UpdateTenantUserRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin


def _require_tenant_admin(grants: SiteRoleGrantRepository, context: AuthContext) -> None:
    live = grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
    assert_is_tenant_admin(live)


def provisional_display_name(email: str) -> str:
    """Placeholder the invitee does not keep; replaced from IdP on first login."""
    local = email.strip().split("@", 1)[0].strip()
    return (local or email.strip())[:255]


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
