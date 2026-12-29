"""Authentication HTTP routes (FR-1.2)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.session_store import SessionStore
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
from piggies_vetpharma_track.application.use_cases.update_my_profile import (
    UpdateMyProfileCommand,
    UpdateMyProfileHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import (
    ExternalLoginRejectedError,
    InvalidCredentialsError,
    OAuthProviderDisabledError,
)
from piggies_vetpharma_track.domain.identity.permissions import permissions_for_role
from piggies_vetpharma_track.infrastructure.auth.cognito_idp import (
    CognitoIdpClient,
    CognitoMfaChallenge,
    CognitoPasswordResult,
)
from piggies_vetpharma_track.infrastructure.auth.oauth_flow import oauth_provider_configs
from piggies_vetpharma_track.infrastructure.config.settings import Settings, assert_cognito_redirect_uri
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.presentation.api.ai_throttle import client_key as _client_key
from piggies_vetpharma_track.presentation.api.auth_rate_limit import (
    allow_authorize_attempt,
    allow_cognito_exchange_attempt,
    allow_login_attempt,
)
from piggies_vetpharma_track.presentation.api.deps import (
    get_app_settings,
    get_auth_context,
    get_cognito_idp_client,
    get_complete_cognito_login_handler,
    get_complete_external_login_handler,
    get_db_session,
    get_idempotency_gate,
    get_issue_access_token_handler,
    get_select_external_tenant_handler,
    get_session_store,
    get_start_external_login_handler,
    get_tenant_db_session,
    get_update_my_profile_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.auth import (
    AuthContextResponse,
    CognitoAuthorizeRequest,
    CognitoAuthorizeResponse,
    CognitoCodeExchangeRequest,
    CognitoExchangeRequest,
    CognitoMfaRequiredResponse,
    LoginRequest,
    MyProfileResponse,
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
    UpdateMyProfileRequestBody,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _require_direct_portal(settings: Settings) -> None:
    """Public cutover: password + direct Google/GitHub must not mint sessions."""
    if not settings.public_direct_auth:
        raise OAuthProviderDisabledError()


def _throttle_or_429(allowed: bool) -> None:
    if not allowed:
        raise HTTPException(status_code=429, detail="Too many attempts; try again shortly")


def _require_cognito_redirect(settings: Settings, redirect_uri: str) -> None:
    try:
        assert_cognito_redirect_uri(settings, redirect_uri)
    except ValueError as exc:
        raise ExternalLoginRejectedError("bad_redirect") from exc


@router.post(
    "/token",
    response_model=TenantSelectionResponse | CognitoMfaRequiredResponse,
)
def issue_token(  # pylint: disable=too-many-positional-arguments
    body: LoginRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    handler: Annotated[IssueAccessTokenHandler, Depends(get_issue_access_token_handler)],
    cognito_handler: Annotated[
        CompleteCognitoLoginHandler,
        Depends(get_complete_cognito_login_handler),
    ],
    cognito: Annotated[CognitoIdpClient | None, Depends(get_cognito_idp_client)],
) -> TenantSelectionResponse | CognitoMfaRequiredResponse:
    """Prove email and password. Session only after tenant choice.

    Public Cognito cutover: authenticate against Cognito (incl. MFA challenge).
    LAN / compose: local password DB when ``public_direct_auth``.
    """
    email_key = str(body.email).strip().lower()
    _throttle_or_429(allow_login_attempt(f"login:{email_key}:{_client_key(request)}"))
    _throttle_or_429(allow_login_attempt(f"login:email:{email_key}"))
    if settings.cognito_password_enabled() and not settings.public_direct_auth:
        if cognito is None:
            raise OAuthProviderDisabledError()
        return _cognito_password_login(body, cognito=cognito, cognito_handler=cognito_handler)
    _require_direct_portal(settings)
    outcome = handler.handle(IssueAccessTokenCommand(email=str(body.email), password=body.password))
    return _selection_response(outcome)


@router.get("/oauth/providers", response_model=OAuthProvidersResponse)
def list_oauth_providers(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> OAuthProvidersResponse:
    """Report which providers are fully configured. Does not reveal secrets."""
    if settings.cognito_enabled() and not settings.public_direct_auth:
        # Piggies portal UI + Cognito federation (Google/GitHub IdPs on the pool).
        return OAuthProvidersResponse(
            google=True,
            github=True,
            cognito=True,
            direct_portal=True,
        )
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
    request: Request,
    handler: Annotated[CompleteCognitoLoginHandler, Depends(get_complete_cognito_login_handler)],
) -> TenantSelectionResponse:
    """Prove a Cognito ID token and name the tenants the person may enter."""
    _throttle_or_429(allow_cognito_exchange_attempt(f"cognito-exchange:{_client_key(request)}"))
    outcome = handler.handle(CompleteCognitoLoginCommand(id_token=body.id_token))
    return _selection_response(outcome)


@router.post("/cognito/authorize", response_model=CognitoAuthorizeResponse)
def start_cognito_authorize(
    body: CognitoAuthorizeRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    cognito: Annotated[CognitoIdpClient | None, Depends(get_cognito_idp_client)],
) -> CognitoAuthorizeResponse:
    """Return Cognito Hosted UI authorize URL (optional federated IdP)."""
    if cognito is None:
        raise OAuthProviderDisabledError()
    _throttle_or_429(allow_authorize_attempt(f"authorize:{_client_key(request)}"))
    _require_cognito_redirect(settings, body.redirect_uri)
    idp = (body.identity_provider or "").strip() or None
    if idp is not None and idp not in {"Google", "GitHub"}:
        raise ExternalLoginRejectedError("unknown_idp")
    return CognitoAuthorizeResponse(
        authorization_url=cognito.authorization_url(
            redirect_uri=body.redirect_uri,
            state=body.state,
            code_challenge=body.code_challenge,
            identity_provider=idp,
            lang=(body.lang or "").strip() or None,
            login_hint=(body.login_hint or "").strip() or None,
        )
    )


@router.post("/cognito/callback", response_model=TenantSelectionResponse)
def complete_cognito_code(
    body: CognitoCodeExchangeRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    cognito: Annotated[CognitoIdpClient | None, Depends(get_cognito_idp_client)],
    handler: Annotated[CompleteCognitoLoginHandler, Depends(get_complete_cognito_login_handler)],
) -> TenantSelectionResponse:
    """Exchange Cognito authorization code (PKCE) for a tenant-choice ticket."""
    if cognito is None:
        raise OAuthProviderDisabledError()
    _throttle_or_429(allow_cognito_exchange_attempt(f"cognito-callback:{_client_key(request)}"))
    _require_cognito_redirect(settings, body.redirect_uri)
    id_token = cognito.exchange_authorization_code(
        code=body.code,
        redirect_uri=body.redirect_uri,
        code_verifier=body.code_verifier,
    )
    outcome = handler.handle(CompleteCognitoLoginCommand(id_token=id_token))
    return _selection_response(outcome)


def _cognito_password_login(
    body: LoginRequest,
    *,
    cognito: CognitoIdpClient,
    cognito_handler: CompleteCognitoLoginHandler,
) -> TenantSelectionResponse | CognitoMfaRequiredResponse:
    email = str(body.email).strip()
    if body.mfa_session and body.mfa_code:
        result = cognito.respond_mfa(
            username=email,
            session=body.mfa_session.strip(),
            code=body.mfa_code.strip(),
            challenge_name=(body.mfa_challenge or "SOFTWARE_TOKEN_MFA").strip() or "SOFTWARE_TOKEN_MFA",
        )
        outcome = cognito_handler.handle(CompleteCognitoLoginCommand(id_token=result.id_token))
        return _selection_response(outcome)
    try:
        outcome_auth: CognitoPasswordResult | CognitoMfaChallenge = cognito.initiate_password(
            username=email,
            password=body.password,
        )
    except ExternalLoginRejectedError:
        raise InvalidCredentialsError() from None
    if isinstance(outcome_auth, CognitoMfaChallenge):
        return CognitoMfaRequiredResponse(
            mfa_session=outcome_auth.session,
            mfa_challenge=outcome_auth.challenge_name,
            username=outcome_auth.username,
        )
    selection = cognito_handler.handle(CompleteCognitoLoginCommand(id_token=outcome_auth.id_token))
    return _selection_response(selection)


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
    profile_handler: Annotated[UpdateMyProfileHandler, Depends(get_update_my_profile_handler)],
) -> AuthContextResponse:
    """Return identity, grants, profile fields, and the permissions those grants bundle."""
    stored = SqlAlchemySiteRoleGrantRepository(session).stored_permissions(tenant_id=context.tenant_id)
    grouped: dict[UUID, set[str]] = {}
    for grant in context.site_role_grants:
        grouped.setdefault(grant.site_id, set()).update(permissions_for_role(grant.role_code, stored))
    profile = profile_handler.load(context)
    return AuthContextResponse(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        email=context.email,
        display_name=profile.display_name,
        display_name_provisional=profile.display_name_provisional,
        password_changeable=profile.password_changeable,
        linked_providers=list(profile.linked_providers),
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


@router.patch("/me", response_model=MyProfileResponse)
def update_me(
    body: UpdateMyProfileRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateMyProfileHandler, Depends(get_update_my_profile_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> MyProfileResponse | JSONResponse:
    """Update the caller's display name and/or local password (social: password disabled)."""

    def execute() -> tuple[int, MyProfileResponse]:
        handler.handle(
            context,
            UpdateMyProfileCommand(
                display_name=body.display_name,
                current_password=body.current_password,
                new_password=body.new_password,
            ),
        )
        profile = handler.load(context)
        return status.HTTP_200_OK, MyProfileResponse(
            email=profile.email,
            display_name=profile.display_name,
            display_name_provisional=profile.display_name_provisional,
            password_changeable=profile.password_changeable,
            linked_providers=list(profile.linked_providers),
        )

    return gate.run(payload=body.model_dump(mode="json", exclude_none=True), execute=execute)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    sessions: Annotated[SessionStore, Depends(get_session_store)],
) -> Response:
    """Revoke the caller's current session in the backing session store."""
    if context.jti is not None:
        sessions.revoke_session(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            jti=context.jti,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _selection_response(outcome: PasswordLoginSelection | ExternalLoginSelection) -> TenantSelectionResponse:
    """Map a proof result to the public ticket. User ids stay inside the signed token."""
    return TenantSelectionResponse(
        selection_token=outcome.selection_token,
        tenants=[TenantChoiceResponse(slug=choice.slug, name=choice.name) for choice in outcome.tenants],
    )
