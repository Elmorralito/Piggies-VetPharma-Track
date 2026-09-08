"""Authentication HTTP routes (FR-1.2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from piggies_vetpharma_track.application.use_cases.issue_access_token import (
    IssueAccessTokenCommand,
    IssueAccessTokenHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import get_auth_context, get_issue_access_token_handler
from piggies_vetpharma_track.presentation.api.schemas.auth import (
    AuthContextResponse,
    LoginRequest,
    SiteRoleGrantResponse,
    TokenResponse,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/token", response_model=TokenResponse)
def issue_token(
    body: LoginRequest,
    handler: Annotated[IssueAccessTokenHandler, Depends(get_issue_access_token_handler)],
) -> TokenResponse:
    """Authenticate with owned credentials and issue a signed JWT."""
    issued = handler.handle(
        IssueAccessTokenCommand(
            tenant_slug=body.tenant_slug,
            email=str(body.email),
            password=body.password,
        ),
    )
    return TokenResponse(
        access_token=issued.access_token,
        token_type=issued.token_type,
        expires_in=issued.expires_in_seconds,
    )


@router.get("/me", response_model=AuthContextResponse)
def read_me(
    context: Annotated[AuthContext, Depends(get_auth_context)],
) -> AuthContextResponse:
    """Return the tenant, user, and display role context from a valid JWT."""
    return AuthContextResponse(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        email=context.email,
        role_codes=list(context.role_codes),
        site_role_grants=[
            SiteRoleGrantResponse(role_code=grant.role_code, site_id=grant.site_id)
            for grant in context.site_role_grants
        ],
    )
