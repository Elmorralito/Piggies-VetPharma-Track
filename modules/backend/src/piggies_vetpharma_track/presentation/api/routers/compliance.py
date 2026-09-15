"""Compliance HTTP routes (FR-8.3 / NFR-4.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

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
    get_query_withdrawal_clearance_handler,
    get_reconstruct_vfd_evidence_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.compliance import (
    VfdEvidenceLegResponse,
    VfdEvidenceResponse,
    WithdrawalClearanceResponse,
)

router = APIRouter(prefix="/v1/compliance", tags=["compliance"])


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
