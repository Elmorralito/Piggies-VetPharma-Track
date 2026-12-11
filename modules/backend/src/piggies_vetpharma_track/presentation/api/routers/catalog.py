"""Catalog HTTP routes — reference products and stockable items."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from piggies_vetpharma_track.application.ports.catalog_query import InventoryItemDetail
from piggies_vetpharma_track.application.ports.reference_product import (
    ReferenceProductMedical,
    ReferenceProductSnapshot,
)
from piggies_vetpharma_track.application.use_cases.create_inventory_item import (
    CreateInventoryItemCommand,
    CreateInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.delete_inventory_item import (
    DeleteInventoryItemCommand,
    DeleteInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.get_inventory_item import (
    GetInventoryItemCommand,
    GetInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.list_inventory_items import (
    ListInventoryItemsCommand,
    ListInventoryItemsHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_reference_products import (
    CreateReferenceProductCommand,
    CreateReferenceProductHandler,
    DeleteReferenceProductCommand,
    DeleteReferenceProductHandler,
    ListReferenceProductsCommand,
    ListReferenceProductsHandler,
    ListReferenceProductTagsCommand,
    ListReferenceProductTagsHandler,
    UpdateReferenceProductCommand,
    UpdateReferenceProductHandler,
)
from piggies_vetpharma_track.application.use_cases.update_inventory_item import (
    UpdateInventoryItemCommand,
    UpdateInventoryItemHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_inventory_item_handler,
    get_create_reference_product_handler,
    get_delete_inventory_item_handler,
    get_delete_reference_product_handler,
    get_get_inventory_item_handler,
    get_idempotency_gate,
    get_list_inventory_items_handler,
    get_list_reference_product_tags_handler,
    get_list_reference_products_handler,
    get_update_inventory_item_handler,
    get_update_reference_product_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.catalog import (
    CreateInventoryItemRequestBody,
    CreateReferenceProductRequestBody,
    InventoryItemDetailResponse,
    InventoryItemListResponse,
    InventoryItemResponse,
    MedicalProductAttributesResponse,
    ReferenceProductListResponse,
    ReferenceProductResponse,
    ReferenceProductTagListResponse,
    UpdateInventoryItemRequestBody,
    UpdateReferenceProductRequestBody,
)

router = APIRouter(tags=["catalog"])
products_router = APIRouter(prefix="/v1/products", tags=["catalog"])
items_router = APIRouter(prefix="/v1/items", tags=["catalog"])


class DeletedCatalogResourceResponse(BaseModel):
    """Id of a hard-deleted catalog row."""

    deleted: UUID


def _medical_response(medical: object | None) -> MedicalProductAttributesResponse | None:
    if medical is None:
        return None
    return MedicalProductAttributesResponse(
        requires_vfd=medical.requires_vfd,  # type: ignore[attr-defined]
        withdrawal_days=medical.withdrawal_days,  # type: ignore[attr-defined]
        storage_condition=medical.storage_condition,  # type: ignore[attr-defined]
        controlled_schedule=medical.controlled_schedule,  # type: ignore[attr-defined]
        active_ingredient=medical.active_ingredient,  # type: ignore[attr-defined]
    )


def _product_response(product: ReferenceProductSnapshot) -> ReferenceProductResponse:
    return ReferenceProductResponse(
        id=product.id,
        code=product.code,
        name=product.name,
        item_class=product.item_class,
        base_uom=product.base_uom,
        is_active=product.is_active,
        presentation=product.presentation,
        stage_applicability=product.stage_applicability,
        characteristics=product.characteristics,
        how_to_apply=product.how_to_apply,
        warnings=product.warnings,
        bulk_density=product.bulk_density,
        medical=_medical_response(product.medical),
        tags=list(product.tags),
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def _detail_response(item: InventoryItemDetail) -> InventoryItemDetailResponse:
    return InventoryItemDetailResponse(
        id=item.id,
        code=item.code,
        name=item.name,
        item_class=item.item_class,
        base_uom=item.base_uom,
        is_active=item.is_active,
        presentation=item.presentation,
        stage_applicability=item.stage_applicability,
        supplier_sku=item.supplier_sku,
        supplier_id=item.supplier_id,
        unit_price=item.unit_price,
        currency=item.currency,
        iva_percent=item.iva_percent,
        reference_product_id=item.reference_product_id,
        tags=list(item.tags),
        created_at=item.created_at,
        updated_at=item.updated_at,
        author_email=item.author_email,
        author_display_name=item.author_display_name,
        medical=_medical_response(item.medical),
        is_feed_ingredient=item.is_feed_ingredient,
        sack_weight=item.sack_weight,
        bulk_density=item.bulk_density,
    )


@products_router.get("", response_model=ReferenceProductListResponse)
def list_reference_products(  # pylint: disable=too-many-positional-arguments
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListReferenceProductsHandler, Depends(get_list_reference_products_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    include_inactive: Annotated[bool, Query()] = False,
    q: Annotated[str | None, Query(max_length=128)] = None,
    tag: Annotated[str | None, Query(max_length=64)] = None,
) -> ReferenceProductListResponse:
    """List reference products, cursor-paginated; inactive excluded by default."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListReferenceProductsCommand(
            limit=limit,
            cursor=cursor,
            include_inactive=include_inactive,
            q=q,
            tag=tag,
        ),
    )
    return ReferenceProductListResponse(
        items=[_product_response(item) for item in result.items],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@products_router.get("/tags", response_model=ReferenceProductTagListResponse)
def list_reference_product_tags(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListReferenceProductTagsHandler,
        Depends(get_list_reference_product_tags_handler),
    ],
    q: Annotated[str | None, Query(max_length=64)] = None,
) -> ReferenceProductTagListResponse:
    """List distinct normalized product tags scoped to the caller tenant."""
    tags = handler.handle(
        tenant_id=context.tenant_id,
        command=ListReferenceProductTagsCommand(q=q),
    )
    return ReferenceProductTagListResponse(tags=list(tags))


@products_router.post(
    "",
    response_model=ReferenceProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_reference_product(
    body: CreateReferenceProductRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateReferenceProductHandler, Depends(get_create_reference_product_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReferenceProductResponse | JSONResponse:
    """Create a reference product with optional medical attributes (Idempotency-Key required)."""

    def execute() -> tuple[int, ReferenceProductResponse]:
        medical = None
        if body.medical is not None:
            medical = ReferenceProductMedical(
                requires_vfd=body.medical.requires_vfd,
                withdrawal_days=body.medical.withdrawal_days,
                storage_condition=body.medical.storage_condition,
                controlled_schedule=body.medical.controlled_schedule,
                active_ingredient=body.medical.active_ingredient,
            )
        result = handler.handle(
            context=context,
            command=CreateReferenceProductCommand(
                code=body.code,
                name=body.name,
                item_class=body.item_class,
                base_uom=body.base_uom,
                presentation=body.presentation,
                stage_applicability=body.stage_applicability,
                characteristics=body.characteristics,
                how_to_apply=body.how_to_apply,
                warnings=body.warnings,
                bulk_density=body.bulk_density,
                medical=medical,
                tags=body.tags,
            ),
        )
        return status.HTTP_201_CREATED, _product_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@products_router.patch("/{product_id}", response_model=ReferenceProductResponse)
def update_reference_product(
    product_id: UUID,
    body: UpdateReferenceProductRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateReferenceProductHandler, Depends(get_update_reference_product_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReferenceProductResponse | JSONResponse:
    """Update mutable reference-product fields (Idempotency-Key required)."""

    def execute() -> tuple[int, ReferenceProductResponse]:
        medical = None
        if body.medical is not None:
            medical = ReferenceProductMedical(
                requires_vfd=body.medical.requires_vfd,
                withdrawal_days=body.medical.withdrawal_days,
                storage_condition=body.medical.storage_condition,
                controlled_schedule=body.medical.controlled_schedule,
                active_ingredient=body.medical.active_ingredient,
            )
        result = handler.handle(
            context=context,
            command=UpdateReferenceProductCommand(
                product_id=product_id,
                name=body.name,
                presentation=body.presentation,
                clear_presentation=body.clear_presentation,
                stage_applicability=body.stage_applicability,
                clear_stage_applicability=body.clear_stage_applicability,
                characteristics=body.characteristics,
                clear_characteristics=body.clear_characteristics,
                how_to_apply=body.how_to_apply,
                clear_how_to_apply=body.clear_how_to_apply,
                warnings=body.warnings,
                clear_warnings=body.clear_warnings,
                bulk_density=body.bulk_density,
                clear_bulk_density=body.clear_bulk_density,
                medical=medical,
                is_active=body.is_active,
                tags=body.tags,
            ),
        )
        return status.HTTP_200_OK, _product_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@products_router.delete("/{product_id}", response_model=DeletedCatalogResourceResponse)
def delete_reference_product(
    product_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeleteReferenceProductHandler, Depends(get_delete_reference_product_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    replacement_id: Annotated[UUID | None, Query()] = None,
) -> DeletedCatalogResourceResponse | JSONResponse:
    """Hard-delete a reference product; optional replacement_id repoints dependents first."""

    def execute() -> tuple[int, DeletedCatalogResourceResponse]:
        handler.handle(
            context=context,
            command=DeleteReferenceProductCommand(
                product_id=product_id,
                replacement_product_id=replacement_id,
            ),
        )
        return status.HTTP_200_OK, DeletedCatalogResourceResponse(deleted=product_id)

    return gate.run(
        payload={
            "product_id": str(product_id),
            "replacement_id": str(replacement_id) if replacement_id else None,
        },
        execute=execute,
    )


@items_router.get("", response_model=InventoryItemListResponse)
def list_inventory_items(  # pylint: disable=too-many-positional-arguments
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListInventoryItemsHandler, Depends(get_list_inventory_items_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    include_inactive: Annotated[bool, Query()] = False,
    q: Annotated[str | None, Query(max_length=128)] = None,
    tag: Annotated[str | None, Query(max_length=64)] = None,
) -> InventoryItemListResponse:
    """List inventory items, cursor-paginated; inactive excluded by default."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListInventoryItemsCommand(
            limit=limit,
            cursor=cursor,
            include_inactive=include_inactive,
            q=q,
            tag=tag,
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
                presentation=item.presentation,
                stage_applicability=item.stage_applicability,
                supplier_sku=item.supplier_sku,
                supplier_id=item.supplier_id,
                unit_price=item.unit_price,
                currency=item.currency,
                iva_percent=item.iva_percent,
                reference_product_id=item.reference_product_id,
                sack_weight=item.sack_weight,
                bulk_density=item.bulk_density,
                tags=list(item.tags),
                created_at=item.created_at,
                updated_at=item.updated_at,
                author_email=item.author_email,
                author_display_name=item.author_display_name,
            )
            for item in result.items
        ],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@items_router.get("/{item_id}", response_model=InventoryItemDetailResponse)
def get_inventory_item(
    item_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetInventoryItemHandler, Depends(get_get_inventory_item_handler)],
) -> InventoryItemDetailResponse:
    """Get an inventory item with medical and feed-ingredient attributes."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetInventoryItemCommand(item_id=item_id),
    )
    return _detail_response(result)


@items_router.post("", response_model=InventoryItemDetailResponse, status_code=status.HTTP_201_CREATED)
def create_inventory_item(
    body: CreateInventoryItemRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateInventoryItemHandler, Depends(get_create_inventory_item_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> InventoryItemDetailResponse | JSONResponse:
    """Create a stockable item from a reference product (optional supplier offer)."""

    def execute() -> tuple[int, InventoryItemDetailResponse]:
        code = (body.code or "").strip() or None
        name = (body.name or "").strip() or None
        result = handler.handle(
            context=context,
            command=CreateInventoryItemCommand(
                reference_product_id=body.reference_product_id,
                code=code,
                name=name,
                presentation=body.presentation,
                supplier_sku=body.supplier_sku,
                supplier_id=body.supplier_id,
                unit_price=body.unit_price,
                currency=body.currency,
                sack_weight=body.sack_weight,
                iva_percent=body.iva_percent,
            ),
        )
        return status.HTTP_201_CREATED, _detail_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@items_router.patch("/{item_id}", response_model=InventoryItemDetailResponse)
def update_inventory_item(
    item_id: UUID,
    body: UpdateInventoryItemRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateInventoryItemHandler, Depends(get_update_inventory_item_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> InventoryItemDetailResponse | JSONResponse:
    """Update mutable attributes on an inventory item (including feed sack_weight)."""

    def execute() -> tuple[int, InventoryItemDetailResponse]:
        result = handler.handle(
            context=context,
            command=UpdateInventoryItemCommand(
                item_id=item_id,
                name=body.name,
                presentation=body.presentation,
                clear_presentation=body.clear_presentation,
                supplier_sku=body.supplier_sku,
                clear_supplier_sku=body.clear_supplier_sku,
                unit_price=body.unit_price,
                currency=body.currency,
                clear_price=body.clear_price,
                iva_percent=body.iva_percent,
                clear_iva_percent=body.clear_iva_percent,
                sack_weight=body.sack_weight,
                clear_sack_weight=body.clear_sack_weight,
                is_active=body.is_active,
            ),
        )
        return status.HTTP_200_OK, _detail_response(result)

    return gate.run(
        payload={"item_id": str(item_id), **body.model_dump(mode="json")},
        execute=execute,
    )


@items_router.delete("/{item_id}", response_model=DeletedCatalogResourceResponse)
def delete_inventory_item(
    item_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeleteInventoryItemHandler, Depends(get_delete_inventory_item_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    replacement_id: Annotated[UUID | None, Query()] = None,
) -> DeletedCatalogResourceResponse | JSONResponse:
    """Hard-delete an inventory item; optional replacement_id repoints dependents first."""

    def execute() -> tuple[int, DeletedCatalogResourceResponse]:
        handler.handle(
            context=context,
            command=DeleteInventoryItemCommand(
                item_id=item_id,
                replacement_item_id=replacement_id,
            ),
        )
        return status.HTTP_200_OK, DeletedCatalogResourceResponse(deleted=item_id)

    return gate.run(
        payload={
            "item_id": str(item_id),
            "replacement_id": str(replacement_id) if replacement_id else None,
        },
        execute=execute,
    )


router.include_router(products_router)
router.include_router(items_router)
