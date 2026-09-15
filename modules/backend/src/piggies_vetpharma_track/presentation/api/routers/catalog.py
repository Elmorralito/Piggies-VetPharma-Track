"""Catalog HTTP routes (FR-2.4 / FR-9.3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from piggies_vetpharma_track.application.use_cases.list_inventory_items import (
    ListInventoryItemsCommand,
    ListInventoryItemsHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_list_inventory_items_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.catalog import (
    InventoryItemListResponse,
    InventoryItemResponse,
)

router = APIRouter(prefix="/v1/items", tags=["catalog"])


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
