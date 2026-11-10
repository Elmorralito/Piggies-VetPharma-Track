"""Personal API token routes, plus the organization-admin revoke list."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.manage_api_access_tokens import (
    ApiAccessTokenView,
    CreateApiAccessTokenCommand,
    ManageApiAccessTokensHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_idempotency_gate,
    get_manage_api_access_tokens_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.api_access_tokens import (
    ApiAccessTokenListResponse,
    ApiAccessTokenResponse,
    CreateApiAccessTokenRequest,
    CreatedApiAccessTokenResponse,
)

router = APIRouter(prefix="/v1/authorization/api-tokens", tags=["api-access-tokens"])
admin_router = APIRouter(prefix="/v1/admin/api-tokens", tags=["admin-api-access-tokens"])


def _response(view: ApiAccessTokenView) -> ApiAccessTokenResponse:
    return ApiAccessTokenResponse(
        id=view.id,
        name=view.name,
        token_prefix=view.token_prefix,
        created_at=view.created_at,
        expires_at=view.expires_at,
        last_used_at=view.last_used_at,
        revoked_at=view.revoked_at,
        status=view.status,
        owner_user_id=view.owner_user_id,
        owner_email=view.owner_email,
        owner_display_name=view.owner_display_name,
    )


def _without_secret(body: dict[str, Any]) -> dict[str, Any]:
    stored = dict(body)
    stored["secret"] = None
    return stored


@router.get("", response_model=ApiAccessTokenListResponse)
def list_own_tokens(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ManageApiAccessTokensHandler, Depends(get_manage_api_access_tokens_handler)],
) -> ApiAccessTokenListResponse:
    """List the caller's tokens. Requires api_tokens.manage, or organization admin."""
    return ApiAccessTokenListResponse(items=[_response(item) for item in handler.list_own(context)])


@router.post("", response_model=CreatedApiAccessTokenResponse, status_code=status.HTTP_201_CREATED)
def create_token(
    body: CreateApiAccessTokenRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ManageApiAccessTokensHandler, Depends(get_manage_api_access_tokens_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CreatedApiAccessTokenResponse | JSONResponse:
    """Create a token. The secret is returned once and is not written to the idempotency record."""

    def execute() -> tuple[int, CreatedApiAccessTokenResponse]:
        created = handler.create(
            context,
            CreateApiAccessTokenCommand(name=body.name, expires_in_days=body.expires_in_days),
        )
        response = CreatedApiAccessTokenResponse(
            **_response(created.token).model_dump(),
            secret=created.secret,
        )
        return status.HTTP_201_CREATED, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute, persist_body=_without_secret)


@router.post("/{token_id}/revoke", response_model=ApiAccessTokenResponse)
def revoke_own_token(
    token_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ManageApiAccessTokensHandler, Depends(get_manage_api_access_tokens_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ApiAccessTokenResponse | JSONResponse:
    """Revoke one of the caller's tokens."""

    def execute() -> tuple[int, ApiAccessTokenResponse]:
        return status.HTTP_200_OK, _response(handler.revoke_own(context, token_id))

    return gate.run(payload={"token_id": str(token_id)}, execute=execute)


@admin_router.get("", response_model=ApiAccessTokenListResponse)
def list_tenant_tokens(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ManageApiAccessTokensHandler, Depends(get_manage_api_access_tokens_handler)],
) -> ApiAccessTokenListResponse:
    """List every token in the organization. Organization admin only."""
    return ApiAccessTokenListResponse(items=[_response(item) for item in handler.list_tenant(context)])


@admin_router.post("/{token_id}/revoke", response_model=ApiAccessTokenResponse)
def revoke_tenant_token(
    token_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ManageApiAccessTokensHandler, Depends(get_manage_api_access_tokens_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ApiAccessTokenResponse | JSONResponse:
    """Revoke any token in the organization. Does not create tokens for other people."""

    def execute() -> tuple[int, ApiAccessTokenResponse]:
        return status.HTTP_200_OK, _response(handler.revoke_any(context, token_id))

    return gate.run(payload={"token_id": str(token_id)}, execute=execute)
