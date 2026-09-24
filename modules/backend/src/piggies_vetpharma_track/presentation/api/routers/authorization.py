"""Farm/site-scoped authorization HTTP routes (FR-1.4)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.use_cases.assign_site_role_grant import (
    AssignSiteRoleGrantCommand,
    AssignSiteRoleGrantHandler,
)
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_assign_site_role_grant_handler,
    get_auth_context,
    get_authorize_site_scoped_action_handler,
    get_idempotency_gate,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.auth import (
    AssignSiteRoleGrantRequest,
    LocationScopeRequest,
    SiteAuthorizationResponse,
    SiteRoleGrantResponse,
)

router = APIRouter(prefix="/v1/authorization", tags=["authorization"])


def _to_location(body: LocationScopeRequest) -> LocationScopeRef:
    return LocationScopeRef(
        site_id=body.site_id,
        barn_id=body.barn_id,
        pen_id=body.pen_id,
        bin_id=body.bin_id,
    )


@router.post(
    "/approval",
    response_model=SiteAuthorizationResponse,
    status_code=status.HTTP_200_OK,
)
def authorize_approval(
    body: LocationScopeRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        AuthorizeSiteScopedActionHandler,
        Depends(get_authorize_site_scoped_action_handler),
    ],
) -> SiteAuthorizationResponse:
    """Gate cross-scope approval: requires live ``approver`` grant at the site."""
    site_id = handler.assert_approval(
        context,
        AuthorizeSiteActionCommand(location=_to_location(body)),
    )
    return SiteAuthorizationResponse(site_id=site_id)


@router.post(
    "/dispatch",
    response_model=SiteAuthorizationResponse,
    status_code=status.HTTP_200_OK,
)
def authorize_dispatch(
    body: LocationScopeRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        AuthorizeSiteScopedActionHandler,
        Depends(get_authorize_site_scoped_action_handler),
    ],
) -> SiteAuthorizationResponse:
    """Gate cross-scope dispatch: requires live ``inventory_manager`` grant at the site."""
    site_id = handler.assert_dispatch(
        context,
        AuthorizeSiteActionCommand(location=_to_location(body)),
    )
    return SiteAuthorizationResponse(site_id=site_id)


@router.post(
    "/site-role-grants",
    response_model=SiteRoleGrantResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_site_role_grant(
    body: AssignSiteRoleGrantRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[AssignSiteRoleGrantHandler, Depends(get_assign_site_role_grant_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SiteRoleGrantResponse | JSONResponse:
    """Assign a role at a site.

    Caller must be tenant_admin, or inventory_manager at the target site
    (tenant_admin grants require a tenant_admin caller).
    """

    def execute() -> tuple[int, SiteRoleGrantResponse]:
        grant = handler.handle(
            context,
            AssignSiteRoleGrantCommand(
                user_id=body.user_id,
                role_code=body.role_code,
                site_id=body.site_id,
            ),
        )
        return status.HTTP_201_CREATED, SiteRoleGrantResponse(
            role_code=grant.role_code,
            site_id=grant.site_id,
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
