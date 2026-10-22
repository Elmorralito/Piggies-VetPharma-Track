"""Pydantic schemas for tenant-admin user management."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from piggies_vetpharma_track.presentation.api.schemas.auth import SiteRoleGrantResponse


class TenantUserResponse(BaseModel):
    """Directory row for one tenant user."""

    id: UUID
    email: str
    display_name: str
    site_role_grants: list[SiteRoleGrantResponse]


class TenantUserListResponse(BaseModel):
    """Tenant user directory listing."""

    items: list[TenantUserResponse]


class CreateTenantUserRequestBody(BaseModel):
    """Create a user inside the caller's tenant."""

    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field(min_length=1, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=1024)


class UpdateTenantUserRequestBody(BaseModel):
    """Update display name and/or password for a tenant user."""

    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=1024)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> UpdateTenantUserRequestBody:
        """Reject the update unless display_name and/or password is provided."""
        if self.display_name is None and self.password is None:
            msg = "Provide display_name and/or password"
            raise ValueError(msg)
        return self
