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
    """Create a user inside the caller's tenant."""

    email: str
    display_name: str
    password: str | None = None


class CreateTenantUserHandler:
    """Create a tenant user; requires tenant_admin."""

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
        try:
            record = self._users.create_user(
                tenant_id=context.tenant_id,
                request=CreateTenantUserRequest(
                    email=command.email,
                    display_name=command.display_name,
                    password_hash=self._passwords.hash(command.password or secrets.token_urlsafe(32)),
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


@dataclass(frozen=True, slots=True)
class UpdateTenantUserCommand:
    """Update display name and/or password for a tenant user."""

    user_id: UUID
    display_name: str | None = None
    password: str | None = None


class UpdateTenantUserHandler:
    """Update a tenant user; requires tenant_admin."""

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
                    display_name=command.display_name,
                    password_hash=password_hash,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record
