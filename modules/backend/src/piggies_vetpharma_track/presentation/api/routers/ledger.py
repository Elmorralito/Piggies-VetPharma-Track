"""Linked ledger-correction HTTP routes (FR-4.3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.correct_ledger_entry import (
    CorrectLedgerEntryCommand,
    CorrectLedgerEntryHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_correct_ledger_entry_handler,
    get_idempotency_gate,
    require_ledger_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.ledger import (
    CorrectLedgerEntryRequestBody,
    CorrectLedgerEntryResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time

router = APIRouter(
    prefix="/v1/ledger",
    tags=["ledger"],
    dependencies=[Depends(require_ledger_module)],
)


@router.post("/corrections", response_model=CorrectLedgerEntryResponse)
def correct_ledger_entry(
    body: CorrectLedgerEntryRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CorrectLedgerEntryHandler, Depends(get_correct_ledger_entry_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CorrectLedgerEntryResponse | JSONResponse:
    """Insert a full reverse adjustment linked to the original ledger row."""

    def execute() -> tuple[int, CorrectLedgerEntryResponse]:
        result = handler.handle(
            tenant_id=context.tenant_id,
            context=context,
            command=CorrectLedgerEntryCommand(
                original_transaction_id=body.original_transaction_id,
                occurred_at=resolve_event_time(body.occurred_at),
                actor_user_id=context.user_id,
            ),
        )
        response = CorrectLedgerEntryResponse(
            correction_transaction_id=result.correction_transaction_id,
            original_transaction_id=result.original_transaction_id,
            quantity=result.quantity,
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
