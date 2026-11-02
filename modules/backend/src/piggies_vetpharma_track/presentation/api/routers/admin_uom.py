"""Tenant-admin UoM catalog HTTP routes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.uom_catalog import UomTypeRecord, UomUnitRecord
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import (
    CreateUomTypeCommand,
    CreateUomTypeHandler,
    CreateUomUnitCommand,
    CreateUomUnitHandler,
    ListActiveUomUnitsHandler,
    ListUomCatalogCommand,
    ListUomCatalogHandler,
    SeedUomDefaultsCommand,
    SeedUomDefaultsHandler,
    UpdateUomTypeCommand,
    UpdateUomTypeHandler,
    UpdateUomUnitCommand,
    UpdateUomUnitHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_uom_type_handler,
    get_create_uom_unit_handler,
    get_idempotency_gate,
    get_list_active_uom_units_handler,
    get_list_uom_catalog_handler,
    get_seed_uom_defaults_handler,
    get_set_uom_type_active_handler,
    get_set_uom_unit_active_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.admin_uom import (
    CreateUomTypeRequestBody,
    CreateUomUnitRequestBody,
    PatchUomTypeRequestBody,
    PatchUomUnitRequestBody,
    UomCatalogResponse,
    UomTypeResponse,
    UomUnitListResponse,
    UomUnitResponse,
)

router = APIRouter(prefix="/v1/admin/uom", tags=["admin-uom"])
public_units_router = APIRouter(prefix="/v1/uom", tags=["uom"])


def _type_response(record: UomTypeRecord) -> UomTypeResponse:
    return UomTypeResponse(
        id=record.id,
        code=record.code,
        name=record.name,
        name_es=record.name_es,
        is_active=record.is_active,
    )


def _unit_response(record: UomUnitRecord) -> UomUnitResponse:
    return UomUnitResponse(
        id=record.id,
        type_id=record.type_id,
        type_code=record.type_code,
        code=record.code,
        name=record.name,
        name_es=record.name_es,
        is_active=record.is_active,
    )


@router.get("", response_model=UomCatalogResponse)
def list_uom_catalog(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListUomCatalogHandler, Depends(get_list_uom_catalog_handler)],
    include_inactive: Annotated[bool, Query()] = True,
) -> UomCatalogResponse:
    """List the tenant's UoM types and units (tenant_admin only)."""
    types, units = handler.handle(
        context,
        ListUomCatalogCommand(include_inactive=include_inactive),
    )
    return UomCatalogResponse(
        types=[_type_response(row) for row in types],
        units=[_unit_response(row) for row in units],
    )


@router.post("/types", response_model=UomTypeResponse, status_code=status.HTTP_201_CREATED)
def create_uom_type(
    body: CreateUomTypeRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateUomTypeHandler, Depends(get_create_uom_type_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> UomTypeResponse | JSONResponse:
    """Create a UoM type (tenant_admin only; Idempotency-Key required)."""

    def execute() -> tuple[int, UomTypeResponse]:
        record = handler.handle(
            context,
            CreateUomTypeCommand(code=body.code, name=body.name, name_es=body.name_es),
        )
        return status.HTTP_201_CREATED, _type_response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/units", response_model=UomUnitResponse, status_code=status.HTTP_201_CREATED)
def create_uom_unit(
    body: CreateUomUnitRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateUomUnitHandler, Depends(get_create_uom_unit_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> UomUnitResponse | JSONResponse:
    """Create a unit of measure under a type (tenant_admin only; Idempotency-Key required)."""

    def execute() -> tuple[int, UomUnitResponse]:
        record = handler.handle(
            context,
            CreateUomUnitCommand(
                type_id=body.type_id,
                code=body.code,
                name=body.name,
                name_es=body.name_es,
            ),
        )
        return status.HTTP_201_CREATED, _unit_response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/types/{type_id}", response_model=UomTypeResponse)
def patch_uom_type(
    type_id: UUID,
    body: PatchUomTypeRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateUomTypeHandler, Depends(get_set_uom_type_active_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> UomTypeResponse | JSONResponse:
    """Update active flag and/or bilingual labels (tenant_admin only; Idempotency-Key required)."""

    fields = body.model_fields_set

    def execute() -> tuple[int, UomTypeResponse]:
        record = handler.handle(
            context,
            UpdateUomTypeCommand(
                type_id=type_id,
                is_active=body.is_active if "is_active" in fields else None,
                name=body.name if "name" in fields else None,
                name_es=body.name_es if "name_es" in fields else None,
                set_name_es="name_es" in fields,
            ),
        )
        return status.HTTP_200_OK, _type_response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/units/{unit_id}", response_model=UomUnitResponse)
def patch_uom_unit(
    unit_id: UUID,
    body: PatchUomUnitRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateUomUnitHandler, Depends(get_set_uom_unit_active_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> UomUnitResponse | JSONResponse:
    """Update active flag and/or bilingual labels (tenant_admin only; Idempotency-Key required)."""

    fields = body.model_fields_set

    def execute() -> tuple[int, UomUnitResponse]:
        record = handler.handle(
            context,
            UpdateUomUnitCommand(
                unit_id=unit_id,
                is_active=body.is_active if "is_active" in fields else None,
                name=body.name if "name" in fields else None,
                name_es=body.name_es if "name_es" in fields else None,
                set_name_es="name_es" in fields,
            ),
        )
        return status.HTTP_200_OK, _unit_response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/seed-defaults", response_model=UomCatalogResponse)
def seed_uom_defaults(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[SeedUomDefaultsHandler, Depends(get_seed_uom_defaults_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> UomCatalogResponse | JSONResponse:
    """Seed the default UoM types and units (tenant_admin only; Idempotency-Key required)."""

    def execute() -> tuple[int, UomCatalogResponse]:
        types, units = handler.handle(context, SeedUomDefaultsCommand())
        return status.HTTP_200_OK, UomCatalogResponse(
            types=[_type_response(row) for row in types],
            units=[_unit_response(row) for row in units],
        )

    return gate.run(payload={"action": "seed-defaults"}, execute=execute)


@public_units_router.get("/units", response_model=UomUnitListResponse)
def list_active_uom_units(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListActiveUomUnitsHandler, Depends(get_list_active_uom_units_handler)],
    type_id: Annotated[UUID | None, Query()] = None,
) -> UomUnitListResponse:
    """List active units of measure, optionally filtered by type."""
    items = handler.handle(tenant_id=context.tenant_id, type_id=type_id)
    return UomUnitListResponse(items=[_unit_response(row) for row in items])
