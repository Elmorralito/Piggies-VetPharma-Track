"""Tenant-admin supplier identification-type routes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.procurement import SupplierIdentifierTypeRecord
from piggies_vetpharma_track.application.use_cases.manage_supplier_identifier_types import (
    CreateSupplierIdentifierTypeCommand,
    CreateSupplierIdentifierTypeHandler,
    ListSupplierIdentifierTypesCommand,
    ListSupplierIdentifierTypesHandler,
    UpdateSupplierIdentifierTypeCommand,
    UpdateSupplierIdentifierTypeHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_supplier_identifier_type_handler,
    get_idempotency_gate,
    get_list_supplier_identifier_types_handler,
    get_update_supplier_identifier_type_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.admin_supplier_identifier_types import (
    CreateSupplierIdentifierTypeRequestBody,
    PatchSupplierIdentifierTypeRequestBody,
    SupplierIdentifierTypeListResponse,
    SupplierIdentifierTypeResponse,
)

router = APIRouter(prefix="/v1/admin/supplier-identifier-types", tags=["admin-supplier-identifier-types"])


def _response(record: SupplierIdentifierTypeRecord) -> SupplierIdentifierTypeResponse:
    return SupplierIdentifierTypeResponse(
        id=record.id,
        code=record.code,
        name=record.name,
        name_es=record.name_es,
        data_type=record.data_type,  # type: ignore[arg-type]
        is_active=record.is_active,
    )


@router.get("", response_model=SupplierIdentifierTypeListResponse)
def list_supplier_identifier_types(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListSupplierIdentifierTypesHandler, Depends(get_list_supplier_identifier_types_handler)],
) -> SupplierIdentifierTypeListResponse:
    """List identification types, including inactive ones (tenant_admin only)."""
    items = handler.handle(context, ListSupplierIdentifierTypesCommand())
    return SupplierIdentifierTypeListResponse(items=[_response(item) for item in items])


@router.post("", response_model=SupplierIdentifierTypeResponse, status_code=status.HTTP_201_CREATED)
def create_supplier_identifier_type(
    body: CreateSupplierIdentifierTypeRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateSupplierIdentifierTypeHandler, Depends(get_create_supplier_identifier_type_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SupplierIdentifierTypeResponse | JSONResponse:
    """Create an identification type (tenant_admin only; Idempotency-Key required)."""

    def execute() -> tuple[int, SupplierIdentifierTypeResponse]:
        record = handler.handle(
            context,
            CreateSupplierIdentifierTypeCommand(
                code=body.code,
                name=body.name,
                data_type=body.data_type,
                name_es=body.name_es,
            ),
        )
        return status.HTTP_201_CREATED, _response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/{type_id}", response_model=SupplierIdentifierTypeResponse)
def patch_supplier_identifier_type(
    type_id: UUID,
    body: PatchSupplierIdentifierTypeRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        UpdateSupplierIdentifierTypeHandler,
        Depends(get_update_supplier_identifier_type_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SupplierIdentifierTypeResponse | JSONResponse:
    """Update active flag and/or bilingual labels (tenant_admin only; Idempotency-Key required)."""

    fields = body.model_fields_set

    def execute() -> tuple[int, SupplierIdentifierTypeResponse]:
        record = handler.handle(
            context,
            UpdateSupplierIdentifierTypeCommand(
                type_id=type_id,
                is_active=body.is_active if "is_active" in fields else None,
                name=body.name if "name" in fields else None,
                name_es=body.name_es if "name_es" in fields else None,
                set_name_es="name_es" in fields,
            ),
        )
        return status.HTTP_200_OK, _response(record)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
