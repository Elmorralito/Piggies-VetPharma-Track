"""Compliance HTTP routes (FR-8.x / NFR-4.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.compliance import VfdSnapshotView
from piggies_vetpharma_track.application.use_cases.manage_compliance import (
    CreateAnimalGroupCommand,
    CreateAnimalGroupHandler,
    IssueVfdCommand,
    IssueVfdHandler,
    ListAnimalGroupsCommand,
    ListAnimalGroupsHandler,
    ListVfdsCommand,
    ListVfdsHandler,
    RevokeVfdCommand,
    RevokeVfdHandler,
    UpdateAnimalGroupCommand,
    UpdateAnimalGroupHandler,
)
from piggies_vetpharma_track.application.use_cases.query_withdrawal_clearance import (
    QueryWithdrawalClearanceCommand,
    QueryWithdrawalClearanceHandler,
)
from piggies_vetpharma_track.application.use_cases.reconstruct_vfd_evidence import (
    ReconstructVfdEvidenceCommand,
    ReconstructVfdEvidenceHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_animal_group_handler,
    get_idempotency_gate,
    get_issue_vfd_handler,
    get_list_animal_groups_handler,
    get_list_vfds_handler,
    get_query_withdrawal_clearance_handler,
    get_reconstruct_vfd_evidence_handler,
    get_revoke_vfd_handler,
    get_update_animal_group_handler,
    require_compliance_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.compliance import (
    VfdEvidenceLegResponse,
    VfdEvidenceResponse,
    WithdrawalClearanceResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.compliance_ops import (
    AnimalGroupListResponse,
    AnimalGroupResponse,
    CreateAnimalGroupRequestBody,
    IssueVfdRequestBody,
    RevokeVfdRequestBody,
    UpdateAnimalGroupRequestBody,
    VfdListResponse,
    VfdResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time

router = APIRouter(
    prefix="/v1/compliance",
    tags=["compliance"],
    dependencies=[Depends(require_compliance_module)],
)


def _vfd_response(row: VfdSnapshotView) -> VfdResponse:
    return VfdResponse(
        id=row.id,
        authorization_code=row.authorization_code,
        version=row.version,
        item_id=row.item_id,
        animal_group_id=row.animal_group_id,
        dose_limit=row.dose_limit,
        dose_uom=row.dose_uom,
        valid_from=row.valid_from,
        valid_to=row.valid_to,
        revoked_at=row.revoked_at,
        issued_by_user_id=row.issued_by_user_id,
    )


@router.get("/animal-groups", response_model=AnimalGroupListResponse)
def list_animal_groups(
    site_id: Annotated[UUID, Query()],
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListAnimalGroupsHandler, Depends(get_list_animal_groups_handler)],
) -> AnimalGroupListResponse:
    """List animal groups for a site."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListAnimalGroupsCommand(site_id=site_id),
    )
    return AnimalGroupListResponse(
        items=[
            AnimalGroupResponse(
                id=item.id,
                site_id=item.site_id,
                code=item.code,
                name=item.name,
                is_active=item.is_active,
            )
            for item in result
        ],
    )


@router.post(
    "/animal-groups",
    response_model=AnimalGroupResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_animal_group(
    body: CreateAnimalGroupRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateAnimalGroupHandler, Depends(get_create_animal_group_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> AnimalGroupResponse | JSONResponse:
    """Create an animal group at a site (Idempotency-Key required)."""

    def execute() -> tuple[int, AnimalGroupResponse]:
        result = handler.handle(
            context=context,
            command=CreateAnimalGroupCommand(
                site_id=body.site_id,
                code=body.code,
                name=body.name,
            ),
        )
        return status.HTTP_201_CREATED, AnimalGroupResponse(
            id=result.id,
            site_id=result.site_id,
            code=result.code,
            name=result.name,
            is_active=result.is_active,
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/animal-groups/{animal_group_id}", response_model=AnimalGroupResponse)
def update_animal_group(
    animal_group_id: UUID,
    body: UpdateAnimalGroupRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateAnimalGroupHandler, Depends(get_update_animal_group_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> AnimalGroupResponse | JSONResponse:
    """Update an animal group (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "animal_group_id": str(animal_group_id)}

    def execute() -> tuple[int, AnimalGroupResponse]:
        result = handler.handle(
            context=context,
            command=UpdateAnimalGroupCommand(
                animal_group_id=animal_group_id,
                name=body.name,
                code=body.code,
                is_active=body.is_active,
            ),
        )
        return status.HTTP_200_OK, AnimalGroupResponse(
            id=result.id,
            site_id=result.site_id,
            code=result.code,
            name=result.name,
            is_active=result.is_active,
        )

    return gate.run(payload=payload, execute=execute)


@router.get("/vfds", response_model=VfdListResponse)
def list_vfds(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListVfdsHandler, Depends(get_list_vfds_handler)],
    animal_group_id: Annotated[UUID | None, Query()] = None,
    site_id: Annotated[UUID | None, Query()] = None,
) -> VfdListResponse:
    """List VFDs, optionally filtered by animal group or site."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListVfdsCommand(animal_group_id=animal_group_id, site_id=site_id),
    )
    return VfdListResponse(items=[_vfd_response(item) for item in result])


@router.post("/vfds", response_model=VfdResponse, status_code=status.HTTP_201_CREATED)
def issue_vfd(
    body: IssueVfdRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[IssueVfdHandler, Depends(get_issue_vfd_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> VfdResponse | JSONResponse:
    """Issue a VFD authorizing an item for an animal group (Idempotency-Key required)."""

    def execute() -> tuple[int, VfdResponse]:
        result = handler.handle(
            context=context,
            command=IssueVfdCommand(
                authorization_code=body.authorization_code,
                item_id=body.item_id,
                animal_group_id=body.animal_group_id,
                dose_limit=body.dose_limit,
                dose_uom=body.dose_uom,
                valid_from=resolve_event_time(body.valid_from),
                valid_to=body.valid_to,
            ),
        )
        return status.HTTP_201_CREATED, _vfd_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/vfds/{vfd_id}/revoke", response_model=VfdResponse)
def revoke_vfd(
    vfd_id: UUID,
    body: RevokeVfdRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[RevokeVfdHandler, Depends(get_revoke_vfd_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> VfdResponse | JSONResponse:
    """Revoke a VFD (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "vfd_id": str(vfd_id)}

    def execute() -> tuple[int, VfdResponse]:
        result = handler.handle(
            context=context,
            command=RevokeVfdCommand(vfd_id=vfd_id, revoked_at=resolve_event_time(body.revoked_at)),
        )
        return status.HTTP_200_OK, _vfd_response(result)

    return gate.run(payload=payload, execute=execute)


@router.get(
    "/animal-groups/{animal_group_id}/withdrawal-clearance",
    response_model=WithdrawalClearanceResponse,
)
def get_withdrawal_clearance(
    animal_group_id: UUID,
    *,
    item_id: Annotated[UUID, Query()],
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        QueryWithdrawalClearanceHandler,
        Depends(get_query_withdrawal_clearance_handler),
    ],
    response: Response,
    as_of: Annotated[datetime | None, Query()] = None,
) -> WithdrawalClearanceResponse:
    """Compute live withdrawal clearance from treatment (consumption) facts.

    Never cached (NFR-6.2): clearance must reflect the latest ledger treatments.
    """
    response.headers["Cache-Control"] = "no-store"
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=QueryWithdrawalClearanceCommand(
            animal_group_id=animal_group_id,
            item_id=item_id,
            as_of=as_of or datetime.now(tz=UTC),
        ),
    )
    return WithdrawalClearanceResponse(
        animal_group_id=result.animal_group_id,
        item_id=result.item_id,
        last_treatment_date=result.last_treatment_date,
        clear_date=result.clear_date,
        is_clear_now=result.is_clear_now,
        as_of_local_date=result.as_of_local_date,
        timezone=result.timezone,
    )


@router.get("/vfds/{vfd_id}/evidence", response_model=VfdEvidenceResponse)
def get_vfd_evidence(
    vfd_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ReconstructVfdEvidenceHandler,
        Depends(get_reconstruct_vfd_evidence_handler),
    ],
    input_transaction_id: Annotated[UUID | None, Query()] = None,
) -> VfdEvidenceResponse:
    """Reconstruct historical VFD authorization evidence from stored facts."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ReconstructVfdEvidenceCommand(
            vfd_id=vfd_id,
            input_transaction_id=input_transaction_id,
        ),
    )
    return VfdEvidenceResponse(
        vfd_id=result.vfd_id,
        authorization_code=result.authorization_code,
        vfd_version=result.vfd_version,
        item_id=result.item_id,
        animal_group_id=result.animal_group_id,
        dose_limit=result.dose_limit,
        dose_uom=result.dose_uom,
        valid_from=result.valid_from,
        valid_to=result.valid_to,
        revoked_at=result.revoked_at,
        net_consumed_dose=result.net_consumed_dose,
        legs=[
            VfdEvidenceLegResponse(
                input_transaction_id=leg.input_transaction_id,
                movement_type=leg.movement_type,
                item_id=leg.item_id,
                animal_group_id=leg.animal_group_id,
                quantity=leg.quantity,
                quantity_uom=leg.quantity_uom,
                occurred_at=leg.occurred_at,
                actor_user_id=leg.actor_user_id,
                vfd_id=leg.vfd_id,
                vfd_version=leg.vfd_version,
                corrects_transaction_id=leg.corrects_transaction_id,
            )
            for leg in result.legs
        ],
    )
