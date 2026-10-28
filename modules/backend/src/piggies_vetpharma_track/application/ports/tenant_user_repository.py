"""Port for tenant-admin user directory operations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant


@dataclass(frozen=True, slots=True)
class TenantUserRecord:
    """Tenant-scoped user directory row with live grants."""

    id: UUID
    email: str
    admin_label: str
    display_name: str
    display_name_provisional: bool
    is_active: bool
    site_role_grants: tuple[SiteRoleGrant, ...]


@dataclass(frozen=True, slots=True)
class CreateTenantUserRequest:
    """Inputs for creating a tenant user (invite)."""

    email: str
    admin_label: str
    display_name: str
    display_name_provisional: bool
    password_hash: str
    send_platform_invite: bool


@dataclass(frozen=True, slots=True)
class UpdateTenantUserRequest:
    """Partial update for admin-managed fields (not the invitee's display name)."""

    admin_label: str | None = None
    password_hash: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateOwnProfileRequest:
    """Self-service profile fields (display name and/or local password hash)."""

    display_name: str | None = None
    password_hash: str | None = None


class TenantUserRepository(Protocol):
    """Read/write tenant users for the admin console."""

    def list_users(self, *, tenant_id: UUID) -> tuple[TenantUserRecord, ...]:
        """Return all users in the tenant ordered by email."""

    def count_other_active_tenant_admins(
        self,
        *,
        tenant_id: UUID,
        exclude_user_id: UUID,
    ) -> int:
        """Count active memberships with tenant_admin other than ``exclude_user_id``."""

    def get_user(self, *, tenant_id: UUID, user_id: UUID) -> TenantUserRecord:
        """Return one user or raise UserNotFoundError."""

    def create_user(
        self,
        *,
        tenant_id: UUID,
        request: CreateTenantUserRequest,
    ) -> TenantUserRecord:
        """Insert a user; raise DuplicateUserEmailError on email conflict."""

    def update_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        request: UpdateTenantUserRequest,
    ) -> TenantUserRecord:
        """Update admin label/password; raise UserNotFoundError when missing."""

    def get_password_hash(self, *, tenant_id: UUID, user_id: UUID) -> str:
        """Return the stored local password hash; raise UserNotFoundError when missing."""

    def update_own_profile(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        request: UpdateOwnProfileRequest,
    ) -> TenantUserRecord:
        """Update the caller's display name and/or local password hash."""

    def deactivate_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> TenantUserRecord:
        """Soft-deactivate membership; idempotent when already inactive."""

    def adopt_idp_display_name(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        display_name: str,
    ) -> bool:
        """If provisional, set display_name from IdP and clear provisional. Return True if updated."""
