"""HTTP routes for tenant access requests."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.tenant_access_request_repository import (
    TenantAccessRequestRecord,
)
from piggies_vetpharma_track.application.use_cases.manage_tenant_access_requests import (
    AccessRequestConflictError,
    AccessRequestGrant,
    AccessRequestNotFoundError,
    DecideTenantAccessRequestCommand,
    DecideTenantAccessRequestHandler,
    ListTenantAccessRequestsCommand,
    ListTenantAccessRequestsHandler,
)
from piggies_vetpharma_track.application.use_cases.request_tenant_access import (
    RequestTenantAccessCommand,
    RequestTenantAccessHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.auth_rate_limit import allow_access_request_attempt
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_db_session,
    get_decide_tenant_access_request_handler,
    get_idempotency_gate,
    get_list_tenant_access_requests_handler,
    get_request_tenant_access_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.access_requests import (
    DecideTenantAccessRequestBody,
    TenantAccessRequestAcceptedResponse,
    TenantAccessRequestCreateBody,
    TenantAccessRequestListResponse,
    TenantAccessRequestResponse,
)


def _client_key(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",", 1)[0].strip()
    if forwarded:
        return forwarded
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


auth_router = APIRouter(prefix="/v1/auth/tenant-access-requests", tags=["auth"])
admin_router = APIRouter(prefix="/v1/admin/access-requests", tags=["admin-access-requests"])


def _to_admin_response(row: TenantAccessRequestRecord) -> TenantAccessRequestResponse:
    return TenantAccessRequestResponse(
        id=row.id,
        requester_email=row.requester_email,
        requester_sub=row.requester_sub,
        requester_provider=row.requester_provider,
        message=row.message,
        status=row.status,
        created_at=row.created_at,
        expires_at=row.expires_at,
        decided_at=row.decided_at,
        decision_note=row.decision_note,
    )


@auth_router.post(
    "",
    response_model=TenantAccessRequestAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_tenant_access_request(
    body: TenantAccessRequestCreateBody,
    request: Request,
    handler: Annotated[RequestTenantAccessHandler, Depends(get_request_tenant_access_handler)],
    session: Annotated[Session, Depends(get_db_session)],
) -> TenantAccessRequestAcceptedResponse:
    """Submit a join request. Response never reveals whether the tenant exists."""
    if not allow_access_request_attempt(f"access-request:{_client_key(request)}"):
        raise HTTPException(status_code=429, detail="Too many attempts; try again shortly")
    result = handler.handle(
        RequestTenantAccessCommand(
            selection_token=body.selection_token,
            tenant_slug=body.tenant_slug,
            message=body.message,
        ),
    )
    # Handler commits via UoW; keep session consistent if flush-only ever used.
    if session.in_transaction():
        session.commit()
    return TenantAccessRequestAcceptedResponse(accepted=result.accepted)


@admin_router.get("", response_model=TenantAccessRequestListResponse, status_code=status.HTTP_200_OK)
def list_access_requests(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListTenantAccessRequestsHandler, Depends(get_list_tenant_access_requests_handler)],
) -> TenantAccessRequestListResponse:
    """List pending access requests for the caller's tenant."""
    items = handler.handle(context, ListTenantAccessRequestsCommand())
    return TenantAccessRequestListResponse(items=[_to_admin_response(item) for item in items])


@admin_router.post("/{request_id}/decide", response_model=TenantAccessRequestResponse, status_code=status.HTTP_200_OK)
def decide_access_request(
    request_id: UUID,
    body: DecideTenantAccessRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DecideTenantAccessRequestHandler, Depends(get_decide_tenant_access_request_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> TenantAccessRequestResponse | JSONResponse:
    """Approve (with site roles) or reject a pending request."""

    def execute() -> tuple[int, TenantAccessRequestResponse]:
        record = handler.handle(
            context,
            DecideTenantAccessRequestCommand(
                request_id=request_id,
                decision=body.decision,
                grants=tuple(AccessRequestGrant(role_code=g.role_code, site_id=g.site_id) for g in body.grants),
                note=body.note,
                admin_label=body.admin_label,
            ),
        )
        return status.HTTP_200_OK, _to_admin_response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


# Re-export for exception mapping tests / app wiring.
__all__ = [
    "AccessRequestConflictError",
    "AccessRequestNotFoundError",
    "admin_router",
    "auth_router",
]
