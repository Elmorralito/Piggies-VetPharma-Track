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
from piggies_vetpharma_track.application.use_cases.manage_custom_roles import (
    CreateCustomRoleCommand,
    ManageCustomRolesHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import PERMISSION_CATALOG
from piggies_vetpharma_track.presentation.api.deps import (
    get_assign_site_role_grant_handler,
    get_auth_context,
    get_authorize_site_scoped_action_handler,
    get_idempotency_gate,
    get_manage_custom_roles_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.auth import (
    AssignSiteRoleGrantRequest,
    CreateCustomRoleRequest,
    LocationScopeRequest,
    PermissionCatalogItem,
    RoleDefinitionResponse,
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


@router.get("/permissions", response_model=list[PermissionCatalogItem])
def list_permissions(
    _context: Annotated[AuthContext, Depends(get_auth_context)],
) -> list[PermissionCatalogItem]:
    """Catalog of capabilities a custom role can bundle."""
    return [PermissionCatalogItem(code=code, label=label) for code, label in PERMISSION_CATALOG]


@router.get("/roles", response_model=list[RoleDefinitionResponse])
def list_roles(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ManageCustomRolesHandler, Depends(get_manage_custom_roles_handler)],
) -> list[RoleDefinitionResponse]:
    """Built-in and custom roles with the permissions each one bundles."""
    return [
        RoleDefinitionResponse(
            code=role.code,
            name=role.name,
            is_system=role.is_system,
            permissions=list(role.permissions),
        )
        for role in handler.list_roles(context)
    ]


@router.post("/roles", response_model=RoleDefinitionResponse, status_code=status.HTTP_201_CREATED)
def create_role(
    body: CreateCustomRoleRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ManageCustomRolesHandler, Depends(get_manage_custom_roles_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> RoleDefinitionResponse | JSONResponse:
    """Create a custom role. Caller must be tenant_admin."""

    def execute() -> tuple[int, RoleDefinitionResponse]:
        created = handler.create(
            context,
            CreateCustomRoleCommand(code=body.code, name=body.name, permissions=tuple(body.permissions)),
        )
        return status.HTTP_201_CREATED, RoleDefinitionResponse(
            code=created.code,
            name=created.name,
            is_system=created.is_system,
            permissions=list(created.permissions),
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
