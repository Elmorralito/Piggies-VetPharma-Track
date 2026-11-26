"""Stock-policy and replenishment-request HTTP routes (FR-7.1–7.4)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.replenishment_request import (
    ReplenishmentRequestSnapshot,
)
from piggies_vetpharma_track.application.ports.stock_policy import StockPolicySnapshot
from piggies_vetpharma_track.application.use_cases.approve_replenishment_request import (
    ApproveReplenishmentRequestCommand,
    ApproveReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.dispatch_replenishment_request import (
    DispatchReplenishmentRequestCommand,
    DispatchReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.evaluate_reorder_policies import (
    EvaluateReorderPoliciesCommand,
    EvaluateReorderPoliciesHandler,
)
from piggies_vetpharma_track.application.use_cases.list_collection_reads import (
    GetReplenishmentRequestCommand,
    GetReplenishmentRequestHandler,
    ListReplenishmentRequestsCommand,
    ListReplenishmentRequestsHandler,
    ListStockPoliciesCommand,
    ListStockPoliciesHandler,
)
from piggies_vetpharma_track.application.use_cases.prioritize_replenishment_drafts import (
    PrioritizeReplenishmentDraftsHandler,
)
from piggies_vetpharma_track.application.use_cases.reject_replenishment_request import (
    RejectReplenishmentRequestCommand,
    RejectReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.upsert_stock_policy import (
    UpsertStockPolicyCommand,
    UpsertStockPolicyHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.ai_throttle import require_ai_inference_budget
from piggies_vetpharma_track.presentation.api.deps import (
    get_approve_replenishment_request_handler,
    get_auth_context,
    get_dispatch_replenishment_request_handler,
    get_evaluate_reorder_policies_handler,
    get_get_replenishment_request_handler,
    get_idempotency_gate,
    get_list_replenishment_requests_handler,
    get_list_stock_policies_handler,
    get_prioritize_replenishment_drafts_handler,
    get_reject_replenishment_request_handler,
    get_upsert_stock_policy_handler,
    require_replenishment_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time
from piggies_vetpharma_track.presentation.api.schemas.replenishment import (
    DecideReplenishmentRequestBody,
    DispatchReplenishmentRequestBody,
    DraftRequestEventResponse,
    EvaluateReorderPoliciesRequestBody,
    EvaluateReorderPoliciesResponse,
    PrioritizedDraftItemResponse,
    PrioritizeDraftsRequestBody,
    ReplenishmentAiPrioritizeResponse,
    ReplenishmentRequestListResponse,
    ReplenishmentRequestResponse,
    StockPolicyListResponse,
    StockPolicyResponse,
    UpsertStockPolicyRequestBody,
)

router = APIRouter(
    prefix="/v1/replenishment",
    tags=["replenishment"],
    dependencies=[Depends(require_replenishment_module)],
)


def _to_policy_response(snapshot: StockPolicySnapshot) -> StockPolicyResponse:
    return StockPolicyResponse(
        policy_id=snapshot.policy_id,
        item_id=snapshot.item_id,
        bin_id=snapshot.bin_id,
        average_daily_demand=snapshot.average_daily_demand,
        lead_time_days=snapshot.lead_time_days,
        safety_stock=snapshot.safety_stock,
        quantity_uom=snapshot.quantity_uom,
        is_active=snapshot.is_active,
        reorder_point=snapshot.reorder_point,
    )


def _to_request_response(snapshot: ReplenishmentRequestSnapshot) -> ReplenishmentRequestResponse:
    return ReplenishmentRequestResponse(
        request_id=snapshot.request_id,
        stock_policy_id=snapshot.stock_policy_id,
        item_id=snapshot.item_id,
        bin_id=snapshot.bin_id,
        status=snapshot.status,
        version=snapshot.version,
        suggested_qty=snapshot.suggested_qty,
        quantity_uom=snapshot.quantity_uom,
        decided_at=snapshot.decided_at,
        decided_by_user_id=snapshot.decided_by_user_id,
        dispatched_at=snapshot.dispatched_at,
        dispatched_by_user_id=snapshot.dispatched_by_user_id,
    )


@router.get("/policies", response_model=StockPolicyListResponse)
def list_stock_policies(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListStockPoliciesHandler, Depends(get_list_stock_policies_handler)],
    bin_id: Annotated[UUID | None, Query()] = None,
    item_id: Annotated[UUID | None, Query()] = None,
) -> StockPolicyListResponse:
    """List stock policies (reorder min/max), optionally filtered by bin and item."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListStockPoliciesCommand(bin_id=bin_id, item_id=item_id),
    )
    return StockPolicyListResponse(items=[_to_policy_response(item) for item in result])


@router.get("/requests", response_model=ReplenishmentRequestListResponse)
def list_replenishment_requests(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListReplenishmentRequestsHandler, Depends(get_list_replenishment_requests_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> ReplenishmentRequestListResponse:
    """List replenishment requests, cursor-paginated, optionally filtered by status."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListReplenishmentRequestsCommand(limit=limit, cursor=cursor, status=status_filter),
    )
    return ReplenishmentRequestListResponse(
        items=[_to_request_response(item) for item in result.items],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.get("/requests/{request_id}", response_model=ReplenishmentRequestResponse)
def get_replenishment_request(
    request_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetReplenishmentRequestHandler, Depends(get_get_replenishment_request_handler)],
) -> ReplenishmentRequestResponse:
    """Get a replenishment request."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetReplenishmentRequestCommand(request_id=request_id),
    )
    return _to_request_response(result)


@router.put("/policies", response_model=StockPolicyResponse)
def upsert_stock_policy(
    body: UpsertStockPolicyRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpsertStockPolicyHandler, Depends(get_upsert_stock_policy_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> StockPolicyResponse | JSONResponse:
    """Create or replace stock-policy inputs; response includes derived reorder point."""

    def execute() -> tuple[int, StockPolicyResponse]:
        result = handler.handle(
            context=context,
            command=UpsertStockPolicyCommand(
                item_id=body.item_id,
                bin_id=body.bin_id,
                average_daily_demand=body.average_daily_demand,
                lead_time_days=body.lead_time_days,
                safety_stock=body.safety_stock,
                quantity_uom=body.quantity_uom,
                is_active=body.is_active,
            ),
        )
        return status.HTTP_200_OK, _to_policy_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post(
    "/requests/{request_id}/approve",
    response_model=ReplenishmentRequestResponse,
)
def approve_replenishment_request(
    request_id: UUID,
    body: DecideReplenishmentRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ApproveReplenishmentRequestHandler,
        Depends(get_approve_replenishment_request_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReplenishmentRequestResponse | JSONResponse:
    """Approve a draft when ``expected_version`` matches (else 409 STALE_VERSION)."""
    payload = {**body.model_dump(mode="json"), "request_id": str(request_id)}

    def execute() -> tuple[int, ReplenishmentRequestResponse]:
        result = handler.handle(
            context=context,
            command=ApproveReplenishmentRequestCommand(
                request_id=request_id,
                expected_version=body.expected_version,
                decided_at=resolve_event_time(body.decided_at),
            ),
        )
        return status.HTTP_200_OK, _to_request_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/requests/{request_id}/reject",
    response_model=ReplenishmentRequestResponse,
)
def reject_replenishment_request(
    request_id: UUID,
    body: DecideReplenishmentRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        RejectReplenishmentRequestHandler,
        Depends(get_reject_replenishment_request_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReplenishmentRequestResponse | JSONResponse:
    """Reject a draft when ``expected_version`` matches (else 409 STALE_VERSION)."""
    payload = {**body.model_dump(mode="json"), "request_id": str(request_id)}

    def execute() -> tuple[int, ReplenishmentRequestResponse]:
        result = handler.handle(
            context=context,
            command=RejectReplenishmentRequestCommand(
                request_id=request_id,
                expected_version=body.expected_version,
                decided_at=resolve_event_time(body.decided_at),
            ),
        )
        return status.HTTP_200_OK, _to_request_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/requests/{request_id}/dispatch",
    response_model=ReplenishmentRequestResponse,
)
def dispatch_replenishment_request(
    request_id: UUID,
    body: DispatchReplenishmentRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        DispatchReplenishmentRequestHandler,
        Depends(get_dispatch_replenishment_request_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReplenishmentRequestResponse | JSONResponse:
    """Dispatch an approved request; unapproved returns 403 with no PO side effect."""
    payload = {**body.model_dump(mode="json"), "request_id": str(request_id)}

    def execute() -> tuple[int, ReplenishmentRequestResponse]:
        result = handler.handle(
            context=context,
            command=DispatchReplenishmentRequestCommand(
                request_id=request_id,
                dispatched_at=resolve_event_time(body.dispatched_at),
            ),
        )
        return status.HTTP_200_OK, _to_request_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/evaluate",
    response_model=EvaluateReorderPoliciesResponse,
    status_code=status.HTTP_200_OK,
)
def evaluate_reorder_policies(
    body: EvaluateReorderPoliciesRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        EvaluateReorderPoliciesHandler,
        Depends(get_evaluate_reorder_policies_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> EvaluateReorderPoliciesResponse | JSONResponse:
    """Create deduplicated draft requests for breached policies (never auto-approves)."""

    def execute() -> tuple[int, EvaluateReorderPoliciesResponse]:
        result = handler.handle(
            tenant_id=context.tenant_id,
            context=context,
            command=EvaluateReorderPoliciesCommand(
                started_at=resolve_event_time(body.started_at),
            ),
        )
        response = EvaluateReorderPoliciesResponse(
            job_run_id=result.job_run_id,
            status=result.status,
            policies_evaluated=result.policies_evaluated,
            drafts_skipped_duplicate=result.drafts_skipped_duplicate,
            drafts_created=[
                DraftRequestEventResponse(
                    request_id=event.request_id,
                    stock_policy_id=event.stock_policy_id,
                    item_id=event.item_id,
                    bin_id=event.bin_id,
                )
                for event in result.drafts_created
            ],
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/requests/ai-prioritize", response_model=ReplenishmentAiPrioritizeResponse)
def ai_prioritize_replenishment_drafts(
    request: Request,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        PrioritizeReplenishmentDraftsHandler,
        Depends(get_prioritize_replenishment_drafts_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    body: PrioritizeDraftsRequestBody | None = None,
) -> ReplenishmentAiPrioritizeResponse | JSONResponse:
    """User-triggered AI urgency scoring over pending drafts (never auto-approves; FR-7.3)."""
    require_ai_inference_budget(
        request=request,
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        route="replenishment-ai-prioritize",
    )
    effective_body = body or PrioritizeDraftsRequestBody()

    def execute() -> tuple[int, ReplenishmentAiPrioritizeResponse]:
        result = handler.handle(context=context, limit=effective_body.limit)
        return status.HTTP_200_OK, ReplenishmentAiPrioritizeResponse(
            source=result.source,
            degraded=result.degraded,
            degraded_reason=result.degraded_reason,
            drafts_evaluated=result.drafts_evaluated,
            items=[
                PrioritizedDraftItemResponse(
                    request_id=item.request_id,
                    item_id=item.item_id,
                    bin_id=item.bin_id,
                    urgency_score=item.urgency_score,
                    recommended_disposition=item.recommended_disposition,
                    disposition_confidence=item.disposition_confidence,
                    peer_excess_available=item.peer_excess_available,
                )
                for item in result.items
            ],
            latency_ms=result.latency_ms,
        )

    return gate.run(payload=effective_body.model_dump(mode="json"), execute=execute)
