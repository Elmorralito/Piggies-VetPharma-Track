"""Linked ledger-correction HTTP routes (FR-4.3)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.correct_ledger_entry import (
    CorrectLedgerEntryCommand,
    CorrectLedgerEntryHandler,
)
from piggies_vetpharma_track.application.use_cases.correct_purchase_order_metadata import (
    CorrectPurchaseOrderMetadataCommand,
    CorrectPurchaseOrderMetadataHandler,
    RestorePurchaseOrderCommand,
    RestorePurchaseOrderHandler,
    SearchPurchaseOrdersForCorrectionCommand,
    SearchPurchaseOrdersForCorrectionHandler,
    SoftDeletePurchaseOrderCommand,
    SoftDeletePurchaseOrderHandler,
)
from piggies_vetpharma_track.application.use_cases.corrections_phase2 import (
    CorrectPurchaseOrderLineCommand,
    CorrectPurchaseOrderLineHandler,
    CorrectStockTransferMetadataCommand,
    CorrectStockTransferMetadataHandler,
    ListPurchaseOrderLinesForCorrectionCommand,
    ListPurchaseOrderLinesForCorrectionHandler,
    SearchTransfersForCorrectionCommand,
    SearchTransfersForCorrectionHandler,
)
from piggies_vetpharma_track.application.use_cases.list_correction_audits import (
    ListCorrectionAuditsCommand,
    ListCorrectionAuditsHandler,
)
from piggies_vetpharma_track.application.use_cases.search_ledger_transactions import (
    SearchLedgerTransactionsCommand,
    SearchLedgerTransactionsHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_correct_ledger_entry_handler,
    get_correct_purchase_order_line_handler,
    get_correct_purchase_order_metadata_handler,
    get_correct_stock_transfer_metadata_handler,
    get_idempotency_gate,
    get_list_correction_audits_handler,
    get_list_purchase_order_lines_for_correction_handler,
    get_restore_purchase_order_handler,
    get_search_ledger_transactions_handler,
    get_search_purchase_orders_for_correction_handler,
    get_search_transfers_for_correction_handler,
    get_soft_delete_purchase_order_handler,
    require_ledger_module,
    require_transfers_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.ledger import (
    CorrectionAuditHitResponse,
    CorrectionAuditListResponse,
    CorrectLedgerEntryRequestBody,
    CorrectLedgerEntryResponse,
    LedgerTransactionSearchHitResponse,
    LedgerTransactionSearchResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time
from piggies_vetpharma_track.presentation.api.schemas.purchase_order_corrections import (
    CorrectPurchaseOrderLineRequestBody,
    CorrectPurchaseOrderLineResponse,
    CorrectPurchaseOrderMetadataRequestBody,
    CorrectPurchaseOrderMetadataResponse,
    PurchaseOrderCorrectionSearchHitResponse,
    PurchaseOrderCorrectionSearchResponse,
    PurchaseOrderLineCorrectionListResponse,
    PurchaseOrderLineCorrectionViewResponse,
    RestorePurchaseOrderRequestBody,
    SoftDeletePurchaseOrderRequestBody,
)
from piggies_vetpharma_track.presentation.api.schemas.transfer_corrections import (
    CorrectStockTransferMetadataRequestBody,
    CorrectStockTransferMetadataResponse,
    TransferCorrectionSearchHitResponse,
    TransferCorrectionSearchResponse,
)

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


@router.get("/correction-audits", response_model=CorrectionAuditListResponse)
def list_correction_audits(
    *,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListCorrectionAuditsHandler, Depends(get_list_correction_audits_handler)],
) -> CorrectionAuditListResponse:
    """List recent audited corrections (ledger + PO/transfer metadata) for the history table."""
    hits = handler.handle(context, ListCorrectionAuditsCommand(limit=limit))
    return CorrectionAuditListResponse(
        limit=limit,
        items=[
            CorrectionAuditHitResponse(
                kind=hit.kind,
                correction_id=hit.correction_id,
                subject_id=hit.subject_id,
                subject_label=hit.subject_label,
                reason=hit.reason,
                fields_changed=list(hit.fields_changed),
                created_at=hit.created_at,
                actor_user_id=hit.actor_user_id,
                actor_email=hit.actor_email,
                actor_display_name=hit.actor_display_name,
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


@router.get("/purchase-orders", response_model=PurchaseOrderCorrectionSearchResponse)
def search_purchase_orders_for_correction(
    *,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        SearchPurchaseOrdersForCorrectionHandler,
        Depends(get_search_purchase_orders_for_correction_handler),
    ],
) -> PurchaseOrderCorrectionSearchResponse:
    """Find purchase orders to fix header metadata (PO UUID, document SHA, or text)."""
    hits = handler.handle(
        context,
        SearchPurchaseOrdersForCorrectionCommand(q=q, limit=limit),
    )
    return PurchaseOrderCorrectionSearchResponse(
        q=q.strip(),
        limit=limit,
        items=[
            PurchaseOrderCorrectionSearchHitResponse(
                purchase_order_id=hit.purchase_order_id,
                po_number=hit.po_number,
                status=hit.status,
                destination_site_id=hit.destination_site_id,
                destination_site_label=hit.destination_site_label,
                supplier_id=hit.supplier_id,
                supplier_label=hit.supplier_label,
                supplier_invoice_ref=hit.supplier_invoice_ref,
                invoice_date=hit.invoice_date,
                receipt_backed=hit.receipt_backed,
                cancelled_at=hit.cancelled_at,
            )
            for hit in hits
        ],
    )


@router.post(
    "/purchase-order-soft-deletes",
    response_model=CorrectPurchaseOrderMetadataResponse,
)
def soft_delete_purchase_order(
    body: SoftDeletePurchaseOrderRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[SoftDeletePurchaseOrderHandler, Depends(get_soft_delete_purchase_order_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CorrectPurchaseOrderMetadataResponse | JSONResponse:
    """Soft-delete (cancel) a purchase order with no receipts; writes correction audit."""

    def execute() -> tuple[int, CorrectPurchaseOrderMetadataResponse]:
        result = handler.handle(
            context=context,
            command=SoftDeletePurchaseOrderCommand(
                purchase_order_id=body.purchase_order_id,
                reason=body.reason.strip(),
            ),
        )
        response = CorrectPurchaseOrderMetadataResponse(
            correction_id=result.correction_id,
            purchase_order_id=result.purchase_order_id,
            fields_changed=list(result.fields_changed),
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post(
    "/purchase-order-restores",
    response_model=CorrectPurchaseOrderMetadataResponse,
)
def restore_purchase_order(
    body: RestorePurchaseOrderRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[RestorePurchaseOrderHandler, Depends(get_restore_purchase_order_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CorrectPurchaseOrderMetadataResponse | JSONResponse:
    """Restore a soft-deleted purchase order; writes correction audit."""

    def execute() -> tuple[int, CorrectPurchaseOrderMetadataResponse]:
        result = handler.handle(
            context=context,
            command=RestorePurchaseOrderCommand(
                purchase_order_id=body.purchase_order_id,
                reason=body.reason.strip(),
            ),
        )
        response = CorrectPurchaseOrderMetadataResponse(
            correction_id=result.correction_id,
            purchase_order_id=result.purchase_order_id,
            fields_changed=list(result.fields_changed),
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/purchase-order-corrections", response_model=CorrectPurchaseOrderMetadataResponse)
def correct_purchase_order_metadata(
    body: CorrectPurchaseOrderMetadataRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        CorrectPurchaseOrderMetadataHandler,
        Depends(get_correct_purchase_order_metadata_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CorrectPurchaseOrderMetadataResponse | JSONResponse:
    """Apply an audited header correction to a purchase order (site, supplier, dates)."""

    def execute() -> tuple[int, CorrectPurchaseOrderMetadataResponse]:
        result = handler.handle(
            context=context,
            command=CorrectPurchaseOrderMetadataCommand(
                purchase_order_id=body.purchase_order_id,
                reason=body.reason.strip(),
                destination_site_id=body.destination_site_id,
                supplier_id=body.supplier_id,
                invoice_date=body.invoice_date,
                supplier_invoice_ref=body.supplier_invoice_ref,
                fields=frozenset(body.model_fields_set - {"purchase_order_id", "reason"}),
            ),
        )
        response = CorrectPurchaseOrderMetadataResponse(
            correction_id=result.correction_id,
            purchase_order_id=result.purchase_order_id,
            fields_changed=list(result.fields_changed),
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get(
    "/purchase-orders/{purchase_order_id}/lines",
    response_model=PurchaseOrderLineCorrectionListResponse,
)
def list_purchase_order_lines_for_correction(
    purchase_order_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListPurchaseOrderLinesForCorrectionHandler,
        Depends(get_list_purchase_order_lines_for_correction_handler),
    ],
) -> PurchaseOrderLineCorrectionListResponse:
    """Line-level correction context for one purchase order."""
    rows = handler.handle(
        context,
        ListPurchaseOrderLinesForCorrectionCommand(purchase_order_id=purchase_order_id),
    )
    return PurchaseOrderLineCorrectionListResponse(
        purchase_order_id=purchase_order_id,
        items=[
            PurchaseOrderLineCorrectionViewResponse(
                line_id=row.line_id,
                line_number=row.line_number,
                item_id=row.item_id,
                item_code=row.item_code,
                item_name=row.item_name,
                qty_ordered=row.qty_ordered,
                qty_received=row.qty_received,
                qty_uom=row.qty_uom,
                unit_cost=row.unit_cost,
                currency=row.currency,
                cancelled_at=row.cancelled_at,
                can_edit_pricing=row.can_edit_pricing,
                can_adjust_qty=row.can_adjust_qty,
                can_cancel_line=row.can_cancel_line,
                can_substitute_item=row.can_substitute_item,
            )
            for row in rows
        ],
    )


@router.post("/purchase-order-line-corrections", response_model=CorrectPurchaseOrderLineResponse)
def correct_purchase_order_line(
    body: CorrectPurchaseOrderLineRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        CorrectPurchaseOrderLineHandler,
        Depends(get_correct_purchase_order_line_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CorrectPurchaseOrderLineResponse | JSONResponse:
    """Audited line correction (qty, pricing, item, or cancel when nothing received)."""

    def execute() -> tuple[int, CorrectPurchaseOrderLineResponse]:
        skip = {"purchase_order_line_id", "reason", "cancel_line"}
        fields = frozenset(k for k in body.model_fields_set if k not in skip)
        if body.cancel_line:
            fields = fields | {"cancel_line"}
        result = handler.handle(
            context=context,
            command=CorrectPurchaseOrderLineCommand(
                purchase_order_line_id=body.purchase_order_line_id,
                reason=body.reason.strip(),
                qty_ordered=body.qty_ordered,
                unit_cost=body.unit_cost,
                currency=body.currency,
                qty_uom=body.qty_uom,
                item_id=body.item_id,
                cancel_line=body.cancel_line,
                fields=fields,
            ),
        )
        response = CorrectPurchaseOrderLineResponse(
            correction_id=result.correction_id,
            purchase_order_line_id=result.purchase_order_line_id,
            purchase_order_id=result.purchase_order_id,
            fields_changed=list(result.fields_changed),
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get("/transfers", response_model=TransferCorrectionSearchResponse)
def search_transfers_for_correction(
    *,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    _transfers: Annotated[None, Depends(require_transfers_module)],
    handler: Annotated[
        SearchTransfersForCorrectionHandler,
        Depends(get_search_transfers_for_correction_handler),
    ],
) -> TransferCorrectionSearchResponse:
    """Find stock transfers for header fixes or ledger leg links."""
    hits = handler.handle(context, SearchTransfersForCorrectionCommand(q=q, limit=limit))
    return TransferCorrectionSearchResponse(
        q=q.strip(),
        limit=limit,
        items=[
            TransferCorrectionSearchHitResponse(
                transfer_id=hit.transfer_id,
                status=hit.status,
                item_id=hit.item_id,
                item_code=hit.item_code,
                item_name=hit.item_name,
                quantity=hit.quantity,
                quantity_uom=hit.quantity_uom,
                source_bin_id=hit.source_bin_id,
                source_bin_code=hit.source_bin_code,
                destination_bin_id=hit.destination_bin_id,
                destination_bin_code=hit.destination_bin_code,
                outbound_transaction_id=hit.outbound_transaction_id,
                inbound_transaction_id=hit.inbound_transaction_id,
                can_edit_header=hit.can_edit_header,
                can_edit_completed_times=hit.can_edit_completed_times,
                initiated_at=hit.initiated_at,
                completed_at=hit.completed_at,
                source_lot_on_hand=hit.source_lot_on_hand,
            )
            for hit in hits
        ],
    )


@router.post("/transfer-corrections", response_model=CorrectStockTransferMetadataResponse)
def correct_stock_transfer_metadata(
    body: CorrectStockTransferMetadataRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    _transfers: Annotated[None, Depends(require_transfers_module)],
    handler: Annotated[
        CorrectStockTransferMetadataHandler,
        Depends(get_correct_stock_transfer_metadata_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CorrectStockTransferMetadataResponse | JSONResponse:
    """Audited transfer fixes: initiated route/qty/times; completed times only."""

    def execute() -> tuple[int, CorrectStockTransferMetadataResponse]:
        initiated = body.initiated_at
        completed = body.completed_at
        fields = frozenset(body.model_fields_set - {"transfer_id", "reason"})
        result = handler.handle(
            context=context,
            command=CorrectStockTransferMetadataCommand(
                transfer_id=body.transfer_id,
                reason=body.reason.strip(),
                destination_bin_id=body.destination_bin_id,
                initiated_at=resolve_event_time(initiated)
                if initiated is not None and "initiated_at" in fields
                else None,
                completed_at=resolve_event_time(completed)
                if completed is not None and "completed_at" in fields
                else None,
                quantity=body.quantity,
                fields=fields,
            ),
        )
        response = CorrectStockTransferMetadataResponse(
            correction_id=result.correction_id,
            transfer_id=result.transfer_id,
            fields_changed=list(result.fields_changed),
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
