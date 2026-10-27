"""Pydantic schemas for tenant-admin user management."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from piggies_vetpharma_track.presentation.api.schemas.auth import SiteRoleGrantResponse


class TenantUserResponse(BaseModel):
    """Directory row for one tenant user."""

    id: UUID
    email: str
    admin_label: str
    display_name: str
    display_name_provisional: bool
    is_active: bool
    site_role_grants: list[SiteRoleGrantResponse]


class TenantUserListResponse(BaseModel):
    """Tenant user directory listing."""

    items: list[TenantUserResponse]


class CreateTenantUserRequestBody(BaseModel):
    """Invite a user into the caller's tenant."""

    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    admin_label: str = Field(min_length=1, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=1024)
    send_platform_invite: bool = True


class UpdateTenantUserRequestBody(BaseModel):
    """Update admin label and/or LAN password (not the invitee's display name)."""

    admin_label: str | None = Field(default=None, min_length=1, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=1024)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> UpdateTenantUserRequestBody:
        """Reject the update unless admin_label and/or password is provided."""
        if self.admin_label is None and self.password is None:
            msg = "Provide admin_label and/or password"
            raise ValueError(msg)
        return self


class UserActivityItemResponse(BaseModel):
    """One composed activity event (no dedicated activity table)."""

    occurred_at: datetime
    kind: str
    ref_type: str | None = None
    ref_id: UUID | None = None
    details: dict[str, str] = Field(default_factory=dict)


class UserActivityListResponse(BaseModel):
    """Newest-first activity timeline for one directory user."""

    items: list[UserActivityItemResponse]
