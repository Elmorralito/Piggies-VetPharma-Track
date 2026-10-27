"""Tenant-admin user directory HTTP routes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.tenant_user_repository import TenantUserRecord
from piggies_vetpharma_track.application.use_cases.manage_tenant_users import (
    CreateTenantUserCommand,
    CreateTenantUserHandler,
    DeactivateTenantUserCommand,
    DeactivateTenantUserHandler,
    ListTenantUsersCommand,
    ListTenantUsersHandler,
    UpdateTenantUserCommand,
    UpdateTenantUserHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_tenant_user_handler,
    get_deactivate_tenant_user_handler,
    get_idempotency_gate,
    get_list_tenant_users_handler,
    get_update_tenant_user_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.admin_users import (
    CreateTenantUserRequestBody,
    TenantUserListResponse,
    TenantUserResponse,
    UpdateTenantUserRequestBody,
)
from piggies_vetpharma_track.presentation.api.schemas.auth import SiteRoleGrantResponse

router = APIRouter(prefix="/v1/admin/users", tags=["admin-users"])


def _to_response(record: TenantUserRecord) -> TenantUserResponse:
    return TenantUserResponse(
        id=record.id,
        email=record.email,
        admin_label=record.admin_label,
        display_name=record.display_name,
        display_name_provisional=record.display_name_provisional,
        is_active=record.is_active,
        site_role_grants=[
            SiteRoleGrantResponse(role_code=grant.role_code, site_id=grant.site_id) for grant in record.site_role_grants
        ],
    )


@router.get("", response_model=TenantUserListResponse, status_code=status.HTTP_200_OK)
def list_tenant_users(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListTenantUsersHandler, Depends(get_list_tenant_users_handler)],
) -> TenantUserListResponse:
    """List users in the caller's tenant (tenant_admin only)."""
    items = handler.handle(context, ListTenantUsersCommand())
    return TenantUserListResponse(items=[_to_response(item) for item in items])


@router.post("", response_model=TenantUserResponse, status_code=status.HTTP_201_CREATED)
def create_tenant_user(
    body: CreateTenantUserRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateTenantUserHandler, Depends(get_create_tenant_user_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> TenantUserResponse | JSONResponse:
    """Invite a user in the caller's tenant (tenant_admin only)."""

    def execute() -> tuple[int, TenantUserResponse]:
        record = handler.handle(
            context,
            CreateTenantUserCommand(
                email=body.email,
                admin_label=body.admin_label,
                password=body.password or None,
                send_platform_invite=body.send_platform_invite,
            ),
        )
        return status.HTTP_201_CREATED, _to_response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/{user_id}", response_model=TenantUserResponse, status_code=status.HTTP_200_OK)
def update_tenant_user(
    user_id: UUID,
    body: UpdateTenantUserRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateTenantUserHandler, Depends(get_update_tenant_user_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> TenantUserResponse | JSONResponse:
    """Update admin label and/or LAN password (tenant_admin only)."""

    def execute() -> tuple[int, TenantUserResponse]:
        record = handler.handle(
            context,
            UpdateTenantUserCommand(
                user_id=user_id,
                admin_label=body.admin_label,
                password=body.password,
            ),
        )
        return status.HTTP_200_OK, _to_response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/{user_id}/deactivate", response_model=TenantUserResponse, status_code=status.HTTP_200_OK)
def deactivate_tenant_user(
    user_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeactivateTenantUserHandler, Depends(get_deactivate_tenant_user_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> TenantUserResponse | JSONResponse:
    """Soft-deactivate a user in the caller's tenant (tenant_admin only)."""

    def execute() -> tuple[int, TenantUserResponse]:
        record = handler.handle(context, DeactivateTenantUserCommand(user_id=user_id))
        return status.HTTP_200_OK, _to_response(record)

    return gate.run(payload={"user_id": str(user_id)}, execute=execute)
