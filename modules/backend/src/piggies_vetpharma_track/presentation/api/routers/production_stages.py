"""Production-stage routes: public active list, tenant-admin catalog."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.manage_production_stages import (
    CreateProductionStageCommand,
    CreateProductionStageHandler,
    ListProductionStagesCommand,
    ListProductionStagesHandler,
    UpdateProductionStageCommand,
    UpdateProductionStageHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.infrastructure.persistence.repositories.production_stage import ProductionStageRecord
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_production_stage_handler,
    get_idempotency_gate,
    get_list_production_stages_handler,
    get_update_production_stage_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.production_stage import (
    CreateProductionStageRequestBody,
    PatchProductionStageRequestBody,
    ProductionStageListResponse,
    ProductionStageResponse,
)

router = APIRouter(prefix="/v1/admin/production-stages", tags=["admin-production-stages"])
public_router = APIRouter(prefix="/v1/production-stages", tags=["production-stages"])


def _response(record: ProductionStageRecord) -> ProductionStageResponse:
    return ProductionStageResponse(
        id=record.id,
        code=record.code,
        name=record.name,
        name_es=record.name_es,
        description=record.description,
        applies_to_all=record.applies_to_all,
        sort_order=record.sort_order,
        is_active=record.is_active,
    )


@public_router.get("", response_model=ProductionStageListResponse)
def list_active_production_stages(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListProductionStagesHandler, Depends(get_list_production_stages_handler)],
) -> ProductionStageListResponse:
    """Active stages for catalog and location forms."""
    items = handler.handle(context, ListProductionStagesCommand(active_only=True))
    return ProductionStageListResponse(items=[_response(item) for item in items])


@router.get("", response_model=ProductionStageListResponse)
def list_production_stages(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListProductionStagesHandler, Depends(get_list_production_stages_handler)],
) -> ProductionStageListResponse:
    """Every stage, including inactive (tenant_admin only)."""
    items = handler.handle(context, ListProductionStagesCommand(active_only=False))
    return ProductionStageListResponse(items=[_response(item) for item in items])


@router.post("", response_model=ProductionStageResponse, status_code=status.HTTP_201_CREATED)
def create_production_stage(
    body: CreateProductionStageRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateProductionStageHandler, Depends(get_create_production_stage_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ProductionStageResponse | JSONResponse:
    """Create a stage (tenant_admin only; Idempotency-Key required)."""

    def execute() -> tuple[int, ProductionStageResponse]:
        record = handler.handle(
            context,
            CreateProductionStageCommand(
                code=body.code,
                name=body.name,
                name_es=body.name_es,
                description=body.description,
                applies_to_all=body.applies_to_all,
            ),
        )
        return status.HTTP_201_CREATED, _response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/{stage_id}", response_model=ProductionStageResponse)
def patch_production_stage(
    stage_id: UUID,
    body: PatchProductionStageRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateProductionStageHandler, Depends(get_update_production_stage_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ProductionStageResponse | JSONResponse:
    """Update labels, the all-stages flag, or active state (tenant_admin only)."""

    fields = body.model_fields_set

    def execute() -> tuple[int, ProductionStageResponse]:
        record = handler.handle(
            context,
            UpdateProductionStageCommand(
                stage_id=stage_id,
                is_active=body.is_active if "is_active" in fields else None,
                name=body.name if "name" in fields else None,
                name_es=body.name_es if "name_es" in fields else None,
                set_name_es="name_es" in fields,
                description=body.description if "description" in fields else None,
                set_description="description" in fields,
                applies_to_all=body.applies_to_all if "applies_to_all" in fields else None,
            ),
        )
        return status.HTTP_200_OK, _response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
