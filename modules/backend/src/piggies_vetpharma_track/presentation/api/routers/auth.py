"""Authentication HTTP routes (FR-1.2)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.use_cases.complete_cognito_login import (
    CompleteCognitoLoginCommand,
    CompleteCognitoLoginHandler,
)
from piggies_vetpharma_track.application.use_cases.complete_external_login import (
    CompleteExternalLoginCommand,
    CompleteExternalLoginHandler,
    ExternalLoginSelection,
)
from piggies_vetpharma_track.application.use_cases.issue_access_token import (
    IssueAccessTokenCommand,
    IssueAccessTokenHandler,
    PasswordLoginSelection,
)
from piggies_vetpharma_track.application.use_cases.select_external_tenant import (
    SelectExternalTenantCommand,
    SelectExternalTenantHandler,
)
from piggies_vetpharma_track.application.use_cases.start_external_login import (
    StartExternalLoginCommand,
    StartExternalLoginHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import OAuthProviderDisabledError
from piggies_vetpharma_track.domain.identity.permissions import permissions_for_role
from piggies_vetpharma_track.infrastructure.auth.oauth_flow import oauth_provider_configs
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.presentation.api.deps import (
    get_app_settings,
    get_auth_context,
    get_complete_cognito_login_handler,
    get_complete_external_login_handler,
    get_db_session,
    get_issue_access_token_handler,
    get_select_external_tenant_handler,
    get_start_external_login_handler,
    get_tenant_db_session,
)
from piggies_vetpharma_track.presentation.api.schemas.auth import (
    AuthContextResponse,
    CognitoExchangeRequest,
    LoginRequest,
    OAuthAuthorizeRequest,
    OAuthAuthorizeResponse,
    OAuthCallbackRequest,
    OAuthProvidersResponse,
    OAuthSelectTenantRequest,
    SitePermissionsResponse,
    SiteRoleGrantResponse,
    TenantChoiceResponse,
    TenantSelectionResponse,
    TokenResponse,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _require_direct_portal(settings: Settings) -> None:
    """Public cutover: password + direct Google/GitHub must not mint sessions."""
    if not settings.public_direct_auth:
        raise OAuthProviderDisabledError()


@router.post("/token", response_model=TenantSelectionResponse)
def issue_token(
    body: LoginRequest,
    settings: Annotated[Settings, Depends(get_app_settings)],
    handler: Annotated[IssueAccessTokenHandler, Depends(get_issue_access_token_handler)],
) -> TenantSelectionResponse:
    """Prove email and password. The session is issued only after a tenant is chosen."""
    _require_direct_portal(settings)
    outcome = handler.handle(IssueAccessTokenCommand(email=str(body.email), password=body.password))
    return _selection_response(outcome)


@router.get("/oauth/providers", response_model=OAuthProvidersResponse)
def list_oauth_providers(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> OAuthProvidersResponse:
    """Report which providers are fully configured. Does not reveal secrets."""
    # When public_direct_auth is false, hide password/social buttons even if OAuth apps exist (LAN-only).
    enabled = oauth_provider_configs(settings) if settings.public_direct_auth else {}
    return OAuthProvidersResponse(
        google="google" in enabled,
        github="github" in enabled,
        cognito=settings.cognito_enabled(),
        direct_portal=settings.public_direct_auth,
    )


@router.post("/cognito/exchange", response_model=TenantSelectionResponse)
def exchange_cognito_identity(
    body: CognitoExchangeRequest,
    handler: Annotated[CompleteCognitoLoginHandler, Depends(get_complete_cognito_login_handler)],
) -> TenantSelectionResponse:
    """Prove a Cognito ID token and name the tenants the person may enter."""
    outcome = handler.handle(CompleteCognitoLoginCommand(id_token=body.id_token))
    return _selection_response(outcome)


@router.post("/oauth/authorize", response_model=OAuthAuthorizeResponse)
def start_oauth(
    body: OAuthAuthorizeRequest,
    settings: Annotated[Settings, Depends(get_app_settings)],
    handler: Annotated[StartExternalLoginHandler, Depends(get_start_external_login_handler)],
) -> OAuthAuthorizeResponse:
    """Return the provider authorize URL. Unknown tenants are not disclosed here."""
    _require_direct_portal(settings)
    url = handler.handle(
        StartExternalLoginCommand(
            provider=body.provider,
            redirect_uri=body.redirect_uri,
            state=body.state,
            nonce=body.nonce,
            code_challenge=body.code_challenge,
        ),
    )
    return OAuthAuthorizeResponse(authorization_url=url)


@router.post("/oauth/callback", response_model=TenantSelectionResponse)
def complete_oauth(
    body: OAuthCallbackRequest,
    settings: Annotated[Settings, Depends(get_app_settings)],
    handler: Annotated[CompleteExternalLoginHandler, Depends(get_complete_external_login_handler)],
) -> TenantSelectionResponse:
    """Prove the provider account and name the tenants the person may enter."""
    _require_direct_portal(settings)
    outcome = handler.handle(
        CompleteExternalLoginCommand(
            provider=body.provider,
            tenant_slug=body.tenant_slug,
            redirect_uri=body.redirect_uri,
            code=body.code,
            code_verifier=body.code_verifier,
            nonce=body.nonce,
        ),
    )
    return _selection_response(outcome)


@router.post("/oauth/select-tenant", response_model=TokenResponse)
def select_oauth_tenant(
    body: OAuthSelectTenantRequest,
    handler: Annotated[SelectExternalTenantHandler, Depends(get_select_external_tenant_handler)],
    session: Annotated[Session, Depends(get_db_session)],
) -> TokenResponse:
    """Issue the session for one tenant named on a tenant-choice ticket."""
    issued = handler.handle(
        SelectExternalTenantCommand(selection_token=body.selection_token, tenant_slug=body.tenant_slug),
    )
    session.commit()
    return TokenResponse(
        access_token=issued.access_token,
        token_type=issued.token_type,
        expires_in=issued.expires_in_seconds,
    )


@router.get("/me", response_model=AuthContextResponse)
def read_me(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> AuthContextResponse:
    """Return identity, grants, and the permissions those grants bundle."""
    stored = SqlAlchemySiteRoleGrantRepository(session).stored_permissions(tenant_id=context.tenant_id)
    grouped: dict[UUID, set[str]] = {}
    for grant in context.site_role_grants:
        grouped.setdefault(grant.site_id, set()).update(permissions_for_role(grant.role_code, stored))
    return AuthContextResponse(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        email=context.email,
        role_codes=list(context.role_codes),
        site_role_grants=[
            SiteRoleGrantResponse(role_code=grant.role_code, site_id=grant.site_id)
            for grant in context.site_role_grants
        ],
        site_permissions=[
            SitePermissionsResponse(site_id=site_id, permissions=sorted(codes))
            for site_id, codes in sorted(grouped.items(), key=lambda item: str(item[0]))
        ],
    )


def _selection_response(outcome: PasswordLoginSelection | ExternalLoginSelection) -> TenantSelectionResponse:
    """Map a proof result to the public ticket. User ids stay inside the signed token."""
    return TenantSelectionResponse(
        selection_token=outcome.selection_token,
        tenants=[TenantChoiceResponse(slug=choice.slug, name=choice.name) for choice in outcome.tenants],
    )
