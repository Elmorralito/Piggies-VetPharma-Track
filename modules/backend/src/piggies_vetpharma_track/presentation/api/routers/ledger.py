"""Linked ledger-correction HTTP routes (FR-4.3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.correct_ledger_entry import (
    CorrectLedgerEntryCommand,
    CorrectLedgerEntryHandler,
)
from piggies_vetpharma_track.application.use_cases.search_ledger_transactions import (
    SearchLedgerTransactionsCommand,
    SearchLedgerTransactionsHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_correct_ledger_entry_handler,
    get_idempotency_gate,
    get_search_ledger_transactions_handler,
    require_ledger_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.ledger import (
    CorrectLedgerEntryRequestBody,
    CorrectLedgerEntryResponse,
    LedgerTransactionSearchHitResponse,
    LedgerTransactionSearchResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time

router = APIRouter(
    prefix="/v1/ledger",
    tags=["ledger"],
    dependencies=[Depends(require_ledger_module)],
)


@router.get("/transactions", response_model=LedgerTransactionSearchResponse)
def search_ledger_transactions(
    *,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        SearchLedgerTransactionsHandler,
        Depends(get_search_ledger_transactions_handler),
    ],
) -> LedgerTransactionSearchResponse:
    """Search recent ledger rows by product, actor, movement type, lot, or txn id."""
    hits = handler.handle(
        context,
        SearchLedgerTransactionsCommand(q=q, limit=limit),
    )
    return LedgerTransactionSearchResponse(
        q=q.strip(),
        limit=limit,
        items=[
            LedgerTransactionSearchHitResponse(
                transaction_id=hit.transaction_id,
                movement_type=hit.movement_type,
                quantity=hit.quantity,
                quantity_uom=hit.quantity_uom,
                occurred_at=hit.occurred_at,
                item_id=hit.item_id,
                item_code=hit.item_code,
                item_name=hit.item_name,
                bin_id=hit.bin_id,
                bin_code=hit.bin_code,
                lot_id=hit.lot_id,
                lot_code=hit.lot_code,
                actor_user_id=hit.actor_user_id,
                actor_email=hit.actor_email,
                actor_display_name=hit.actor_display_name,
                already_corrected=hit.already_corrected,
            )
            for hit in hits
        ],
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
