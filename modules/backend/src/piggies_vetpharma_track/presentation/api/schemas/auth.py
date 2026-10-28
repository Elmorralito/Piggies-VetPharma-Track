"""Pydantic request/response schemas for authentication and authorization."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class LoginRequest(BaseModel):
    """Password proof. The tenant is chosen after this succeeds."""

    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=1024)
    # Cognito SOFTWARE_TOKEN_MFA / SMS_MFA follow-up (optional).
    mfa_code: str | None = Field(default=None, max_length=16)
    mfa_session: str | None = Field(default=None, max_length=2048)
    mfa_challenge: str | None = Field(default=None, max_length=64)


class OAuthProvidersResponse(BaseModel):
    """Which social providers are fully configured. Secrets are not included."""

    google: bool
    github: bool
    cognito: bool = False
    # True when the Piggies portal UI should render (locale / email-first / socials).
    # On public Cognito cutover this stays true; LAN direct IdPs are separate.
    direct_portal: bool = True


class CognitoExchangeRequest(BaseModel):
    """Cognito ID token after Hosted UI / Envoy OIDC. Tenant is chosen next."""

    id_token: str = Field(min_length=20, max_length=8192)


class CognitoAuthorizeRequest(BaseModel):
    """Start Cognito Hosted UI authorize (federated IdP optional)."""

    redirect_uri: str = Field(min_length=8, max_length=500)
    state: str = Field(min_length=32, max_length=128)
    code_challenge: str = Field(min_length=43, max_length=128)
    identity_provider: str | None = Field(default=None, max_length=64)
    lang: str | None = Field(default=None, max_length=16)
    login_hint: str | None = Field(default=None, max_length=320)


class CognitoAuthorizeResponse(BaseModel):
    """Browser redirect target for Cognito authorize."""

    authorization_url: str


class CognitoCodeExchangeRequest(BaseModel):
    """Authorization code + PKCE verifier → tenant-choice ticket."""

    redirect_uri: str = Field(min_length=8, max_length=500)
    code: str = Field(min_length=1, max_length=2048)
    code_verifier: str = Field(min_length=43, max_length=128)


class CognitoMfaRequiredResponse(BaseModel):
    """Password accepted; MFA code required before a choice ticket is issued."""

    mfa_required: bool = True
    mfa_session: str
    mfa_challenge: str
    username: str


class OAuthAuthorizeRequest(BaseModel):
    """Start a provider redirect. An empty slug is allowed once the account is already linked."""

    provider: str = Field(pattern=r"^(google|github)$")
    tenant_slug: str = Field(default="", max_length=100)
    redirect_uri: str = Field(min_length=8, max_length=500)
    state: str = Field(min_length=32, max_length=128)
    nonce: str = Field(min_length=32, max_length=128)
    code_challenge: str = Field(min_length=43, max_length=128)


class OAuthAuthorizeResponse(BaseModel):
    """Browser redirect target. Never includes the client secret."""

    authorization_url: str


class OAuthCallbackRequest(BaseModel):
    """Authorization code plus the PKCE verifier from the httpOnly transaction cookie."""

    provider: str = Field(pattern=r"^(google|github)$")
    tenant_slug: str = Field(default="", max_length=100)
    redirect_uri: str = Field(min_length=8, max_length=500)
    code: str = Field(min_length=1, max_length=2048)
    code_verifier: str = Field(min_length=43, max_length=128)
    nonce: str = Field(min_length=32, max_length=128)
    state: str = Field(min_length=32, max_length=128)


class TenantChoiceResponse(BaseModel):
    """One tenant a social account may enter."""

    slug: str
    name: str


class TenantSelectionResponse(BaseModel):
    """A choice ticket. This is not a session and has no access token."""

    selection_required: bool = True
    selection_token: str
    tenants: list[TenantChoiceResponse]


class OAuthSelectTenantRequest(BaseModel):
    """Exchange a tenant-choice ticket for the session of one allowed tenant."""

    selection_token: str = Field(min_length=20, max_length=4096)
    tenant_slug: str = Field(min_length=1, max_length=100)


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
    display_name: str = ""
    display_name_provisional: bool = False
    password_changeable: bool = True
    linked_providers: list[str] = Field(default_factory=list)
    role_codes: list[str] = Field(
        description="Display-only distinct role codes; do not authorize from this alone.",
    )
    site_role_grants: list[SiteRoleGrantResponse]
    site_permissions: list[SitePermissionsResponse] = Field(default_factory=list)


class UpdateMyProfileRequestBody(BaseModel):
    """Self-service profile update. At least one field required."""

    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    current_password: str | None = Field(default=None, min_length=1, max_length=1024)
    new_password: str | None = Field(default=None, min_length=8, max_length=1024)

    @model_validator(mode="after")
    def require_at_least_one_change(self) -> UpdateMyProfileRequestBody:
        """Reject empty patches and password changes without a current password."""
        if self.display_name is None and self.new_password is None:
            msg = "Provide display_name and/or new_password"
            raise ValueError(msg)
        if self.new_password is not None and not self.current_password:
            msg = "current_password is required when setting new_password"
            raise ValueError(msg)
        return self


class MyProfileResponse(BaseModel):
    """Self-service profile after load or update."""

    email: str
    display_name: str
    display_name_provisional: bool
    password_changeable: bool
    linked_providers: list[str] = Field(default_factory=list)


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
