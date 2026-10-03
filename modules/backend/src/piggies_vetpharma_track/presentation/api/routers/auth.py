"""Authentication HTTP routes (FR-1.2)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.use_cases.issue_access_token import (
    IssueAccessTokenCommand,
    IssueAccessTokenHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import permissions_for_role
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_issue_access_token_handler,
    get_tenant_db_session,
)
from piggies_vetpharma_track.presentation.api.schemas.auth import (
    AuthContextResponse,
    LoginRequest,
    SitePermissionsResponse,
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
