"""Catalog HTTP routes (FR-2.4 / FR-9.3)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.catalog_query import (
    InventoryItemDetail,
    MedicalProductAttributes,
)
from piggies_vetpharma_track.application.use_cases.create_inventory_item import (
    CreateInventoryItemCommand,
    CreateInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.deactivate_inventory_item import (
    DeactivateInventoryItemCommand,
    DeactivateInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.get_inventory_item import (
    GetInventoryItemCommand,
    GetInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.list_inventory_items import (
    ListInventoryItemsCommand,
    ListInventoryItemsHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_inventory_item_handler,
    get_deactivate_inventory_item_handler,
    get_get_inventory_item_handler,
    get_idempotency_gate,
    get_list_inventory_items_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.catalog import (
    CreateInventoryItemRequestBody,
    InventoryItemDetailResponse,
    InventoryItemListResponse,
    InventoryItemResponse,
    MedicalProductAttributesResponse,
)

router = APIRouter(prefix="/v1/items", tags=["catalog"])


def _detail_response(item: InventoryItemDetail) -> InventoryItemDetailResponse:
    medical = None
    if item.medical is not None:
        medical = MedicalProductAttributesResponse(
            requires_vfd=item.medical.requires_vfd,
            withdrawal_days=item.medical.withdrawal_days,
            storage_condition=item.medical.storage_condition,
            controlled_schedule=item.medical.controlled_schedule,
        )
    return InventoryItemDetailResponse(
        id=item.id,
        code=item.code,
        name=item.name,
        item_class=item.item_class,
        base_uom=item.base_uom,
        is_active=item.is_active,
        medical=medical,
        is_feed_ingredient=item.is_feed_ingredient,
    )


@router.get("", response_model=InventoryItemListResponse)
def list_inventory_items(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListInventoryItemsHandler, Depends(get_list_inventory_items_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    include_inactive: Annotated[bool, Query()] = False,
) -> InventoryItemListResponse:
    """List catalog items with opaque cursor pagination and stable (code, id) order."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListInventoryItemsCommand(
            limit=limit,
            cursor=cursor,
            include_inactive=include_inactive,
        ),
    )
    return InventoryItemListResponse(
        items=[
            InventoryItemResponse(
                id=item.id,
                code=item.code,
                name=item.name,
                item_class=item.item_class,
                base_uom=item.base_uom,
                is_active=item.is_active,
            )
            for item in result.items
        ],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.get("/{item_id}", response_model=InventoryItemDetailResponse)
def get_inventory_item(
    item_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetInventoryItemHandler, Depends(get_get_inventory_item_handler)],
) -> InventoryItemDetailResponse:
    """Return one catalog item with subtype fields."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetInventoryItemCommand(item_id=item_id),
    )
    return _detail_response(result)


@router.post("", response_model=InventoryItemDetailResponse, status_code=status.HTTP_201_CREATED)
def create_inventory_item(
    body: CreateInventoryItemRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateInventoryItemHandler, Depends(get_create_inventory_item_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> InventoryItemDetailResponse | JSONResponse:
    """Create a catalog item (inventory_manager at any site)."""

    def execute() -> tuple[int, InventoryItemDetailResponse]:
        medical = None
        if body.medical is not None:
            medical = MedicalProductAttributes(
                requires_vfd=body.medical.requires_vfd,
                withdrawal_days=body.medical.withdrawal_days,
                storage_condition=body.medical.storage_condition,
                controlled_schedule=body.medical.controlled_schedule,
            )
        result = handler.handle(
            context=context,
            command=CreateInventoryItemCommand(
                code=body.code,
                name=body.name,
                item_class=body.item_class,
                base_uom=body.base_uom,
                medical=medical,
            ),
        )
        return status.HTTP_201_CREATED, _detail_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/{item_id}/deactivate", response_model=InventoryItemDetailResponse)
def deactivate_inventory_item(
    item_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        DeactivateInventoryItemHandler,
        Depends(get_deactivate_inventory_item_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> InventoryItemDetailResponse | JSONResponse:
    """Soft-deactivate a catalog item."""
    payload = {"item_id": str(item_id)}

    def execute() -> tuple[int, InventoryItemDetailResponse]:
        result = handler.handle(
            context=context,
            command=DeactivateInventoryItemCommand(item_id=item_id),
        )
        return status.HTTP_200_OK, _detail_response(result)

    return gate.run(payload=payload, execute=execute)
