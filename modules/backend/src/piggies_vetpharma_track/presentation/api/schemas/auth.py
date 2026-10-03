"""Pydantic request/response schemas for authentication and authorization."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class LoginRequest(BaseModel):
    """Owned credential login — tenant slug scopes the email uniqueness domain."""

    tenant_slug: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=1024)


class TokenResponse(BaseModel):
    """Issued bearer token plus expiry metadata."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class SiteRoleGrantResponse(BaseModel):
    """Role authorized at one farm/site (physical ``site``)."""

    role_code: str
    site_id: UUID


class SitePermissionsResponse(BaseModel):
    """Catalog permissions the caller holds at one site, from their grants."""

    site_id: UUID
    permissions: list[str]


class AuthContextResponse(BaseModel):
    """Caller identity exposed by protected routes after JWT validation.

    ``role_codes`` is display-only; authorization uses live site grants.
    ``site_permissions`` is the catalog each grant bundles, for the workbench.
    """

    tenant_id: UUID
    user_id: UUID
    email: str
    role_codes: list[str] = Field(
        description="Display-only distinct role codes; do not authorize from this alone.",
    )
    site_role_grants: list[SiteRoleGrantResponse]
    site_permissions: list[SitePermissionsResponse] = Field(default_factory=list)


class LocationScopeRequest(BaseModel):
    """Exactly one location identifier; deeper nodes resolve to their site."""

    site_id: UUID | None = None
    barn_id: UUID | None = None
    pen_id: UUID | None = None
    bin_id: UUID | None = None

    @model_validator(mode="after")
    def require_exactly_one_location(self) -> LocationScopeRequest:
        """Reject the request unless exactly one of site/barn/pen/bin is set."""
        populated = sum(value is not None for value in (self.site_id, self.barn_id, self.pen_id, self.bin_id))
        if populated != 1:
            msg = "Provide exactly one of site_id, barn_id, pen_id, or bin_id"
            raise ValueError(msg)
        return self


class AssignSiteRoleGrantRequest(BaseModel):
    """Admin assignment of a role at a farm/site."""

    user_id: UUID
    role_code: str = Field(min_length=1, max_length=64)
    site_id: UUID


class PermissionCatalogItem(BaseModel):
    """One assignable capability."""

    code: str
    label: str


class RoleDefinitionResponse(BaseModel):
    """A built-in or custom role and the permissions it bundles."""

    code: str
    name: str
    is_system: bool
    permissions: list[str]


class CreateCustomRoleRequest(BaseModel):
    """Tenant-admin request to add a role from the catalog."""

    code: str = Field(min_length=2, max_length=63, pattern=r"^[a-z][a-z0-9_]+$")
    name: str = Field(min_length=1, max_length=255)
    permissions: list[str] = Field(min_length=1)


class SiteAuthorizationResponse(BaseModel):
    """Resolved site after a successful authorization gate."""

    site_id: UUID
