# pylint: disable=too-many-lines
"""Receipt-import intake routes. Upload retains evidence and does not receive stock."""

from __future__ import annotations

import base64
import binascii
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.pagination import PageRequest
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    ExtractionSummary,
    PendingProductProposalSnapshot,
    ReceiptImportSnapshot,
    StoredDocument,
)
from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    DraftReceiptPurchaseOrderHandler,
    DraftReceiptPurchaseOrderResult,
    LineCorrection,
    ManualReceiptLine,
)
from piggies_vetpharma_track.application.use_cases.manage_receipt_imports import (
    AttachReceiptDocumentCommand,
    AttachReceiptDocumentHandler,
    CancelReceiptImportHandler,
    ChangeReceiptDestinationHandler,
    ChangeReceiptSupplierHandler,
    CreateReceiptImportCommand,
    CreateReceiptImportHandler,
    GetReceiptDocumentContentHandler,
    GetReceiptImportHandler,
    ListEligibleReceiptBinsHandler,
    ListReceiptImportsHandler,
    ReopenReceiptImportHandler,
    RequestExtractionHandler,
)
from piggies_vetpharma_track.application.use_cases.provision_receipt_catalog import (
    ProvisionReceiptCatalogHandler,
)
from piggies_vetpharma_track.application.use_cases.receipt_ai_assist_feedback import (
    ExportDetachedReceiptAiAssistFeedbackHandler,
    ListDetachedReceiptAiAssistFeedbackHandler,
    ListReceiptAiAssistFeedbackHandler,
    SubmitReceiptAiAssistFeedbackCommand,
    SubmitReceiptAiAssistFeedbackHandler,
    UpdateDetachedReceiptAiAssistFeedbackCommand,
    UpdateDetachedReceiptAiAssistFeedbackHandler,
)
from piggies_vetpharma_track.application.use_cases.stage_receipt_pending_product import (
    DeleteReceiptPendingProductHandler,
    StageReceiptPendingProductCommand,
    StageReceiptPendingProductHandler,
)
from piggies_vetpharma_track.application.use_cases.triage_receipt_import import (
    TriageReceiptImportHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.receipt_intelligence.errors import InvalidReceiptPdfError
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import ManualTotalsOverride
from piggies_vetpharma_track.presentation.api.ai_throttle import require_ai_inference_budget
from piggies_vetpharma_track.presentation.api.deps import (
    get_attach_receipt_document_handler,
    get_auth_context,
    get_cancel_receipt_import_handler,
    get_change_receipt_destination_handler,
    get_change_receipt_supplier_handler,
    get_create_receipt_import_handler,
    get_delete_receipt_pending_product_handler,
    get_draft_receipt_purchase_order_handler,
    get_export_detached_receipt_ai_assist_feedback_handler,
    get_get_receipt_document_content_handler,
    get_get_receipt_import_handler,
    get_idempotency_gate,
    get_list_detached_receipt_ai_assist_feedback_handler,
    get_list_eligible_receipt_bins_handler,
    get_list_receipt_ai_assist_feedback_handler,
    get_list_receipt_imports_handler,
    get_provision_receipt_catalog_handler,
    get_reopen_receipt_import_handler,
    get_request_receipt_extraction_handler,
    get_stage_receipt_pending_product_handler,
    get_submit_receipt_ai_assist_feedback_handler,
    get_tenant_db_session,
    get_triage_receipt_import_handler,
    get_update_detached_receipt_ai_assist_feedback_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.receipt_imports import (
    MAX_DELIVERY_WEIGHT_KG,
    AttachReceiptDocumentRequestBody,
    ChangeReceiptDestinationRequestBody,
    ChangeReceiptSupplierRequestBody,
    CreateReceiptImportRequestBody,
    DeletedPendingProductResponse,
    DraftReceiptPurchaseOrderRequestBody,
    EligibleReceiptBinListResponse,
    EligibleReceiptBinResponse,
    ExtractionSummaryResponse,
    InvoiceSegmentResponse,
    LineFragmentResponse,
    PageArtifactResponse,
    PendingProductProposalResponse,
    ProvisionReceiptCatalogRequestBody,
    ProvisionReceiptCatalogResponse,
    ReceiptAiAssistDetachedFeedbackListResponse,
    ReceiptAiAssistFeedbackListResponse,
    ReceiptAiAssistFeedbackRequestBody,
    ReceiptAiAssistFeedbackResponse,
    ReceiptAiAssistLineResponse,
    ReceiptAiAssistResponse,
    ReceiptAiCatalogNearMatchResponse,
    ReceiptDocumentContentResponse,
    ReceiptDocumentResponse,
    ReceiptDraftLineResponse,
    ReceiptDraftOrderResponse,
    ReceiptImportListResponse,
    ReceiptImportResponse,
    ReceiptReconciliationSummaryResponse,
    SackSuggestionResponse,
    StageReceiptPendingProductRequestBody,
    TableSegmentResponse,
    TextTokenResponse,
    TotalComponentResponse,
    UpdateDetachedReceiptAiAssistFeedbackBody,
)

router = APIRouter(prefix="/v1/procurement", tags=["procurement"])


def _document_response(document: StoredDocument | None) -> ReceiptDocumentResponse | None:
    if document is None:
        return None
    return ReceiptDocumentResponse(
        bundle_id=document.bundle_id,
        sha256=document.sha256,
        mime_type=document.mime_type,
        byte_size=document.byte_size,
        page_count=document.page_count,
        original_filename=document.original_filename,
    )


def _extraction_response(extraction: ExtractionSummary | None) -> ExtractionSummaryResponse | None:
    if extraction is None:
        return None
    ai_assist = None
    if extraction.ai_assist:
        ai_assist = ReceiptAiAssistResponse.model_validate(extraction.ai_assist)
    return ExtractionSummaryResponse(
        status=extraction.status,
        input_method=extraction.input_method,
        blocking_codes=list(extraction.blocking_codes),
        submission_blocked=extraction.submission_blocked,
        invoice_numbers=list(extraction.invoice_numbers),
        page_artifact_count=extraction.page_artifact_count,
        pages=[
            PageArtifactResponse(
                page_number=page.page_number,
                input_method=page.input_method,
                extracted_text=page.extracted_text,
                tokens=[TextTokenResponse(text=text, x=x, y=y) for text, x, y in page.tokens],
            )
            for page in extraction.pages
        ],
        invoices=[
            InvoiceSegmentResponse(
                invoice_number=segment.invoice_number,
                start_page=segment.start_page,
                end_page=segment.end_page,
                status=segment.status,
            )
            for segment in extraction.invoices
        ],
        tables=[
            TableSegmentResponse(
                start_page=table.start_page,
                end_page=table.end_page,
                header_signature=table.header_signature,
                continuation=table.continuation,
            )
            for table in extraction.tables
        ],
        lines=[
            LineFragmentResponse(
                page_number=line.page_number,
                line_index=line.line_index,
                raw_text=line.raw_text,
                continuation=line.continuation,
            )
            for line in extraction.lines
        ],
        totals=[
            TotalComponentResponse(
                page_number=total.page_number,
                label=total.label,
                scope=total.scope,
                amount_text=total.amount_text,
            )
            for total in extraction.totals
        ],
        ai_assist=ai_assist,
    )


def _import_response(snapshot: ReceiptImportSnapshot) -> ReceiptImportResponse:
    return ReceiptImportResponse(
        id=snapshot.id,
        supplier_id=snapshot.supplier_id,
        destination_site_id=snapshot.destination_site_id,
        destination_barn_id=snapshot.destination_barn_id,
        state=snapshot.state,
        created_by_user_id=snapshot.created_by_user_id,
        uploaded_at=snapshot.uploaded_at,
        document=_document_response(snapshot.document),
        extraction=_extraction_response(snapshot.extraction),
        receipt_date=snapshot.receipt_date,
        approved_at=snapshot.approved_at,
        cancelled_at=snapshot.cancelled_at,
        intake_context=snapshot.intake_context,
        destination_bin_id=snapshot.destination_bin_id,
    )


def _pending_product_response(item: PendingProductProposalSnapshot) -> PendingProductProposalResponse:
    return PendingProductProposalResponse(
        id=item.id,
        receipt_import_id=item.receipt_import_id,
        line_index=item.line_index,
        raw_text=item.raw_text,
        name=item.name,
        item_class=item.item_class,  # type: ignore[arg-type]
        base_uom=item.base_uom,
        sack_weight=item.sack_weight,
        bulk_density=item.bulk_density,
        requires_vfd=item.requires_vfd,
        withdrawal_days=item.withdrawal_days,
        storage_condition=item.storage_condition,
        active_ingredient=item.active_ingredient,
        qty_ordered=item.qty_ordered,
        qty_uom=item.qty_uom,
        unit_cost=item.unit_cost,
        currency=item.currency,
        status=item.status,  # type: ignore[arg-type]
        materialized_product_id=item.materialized_product_id,
        materialized_item_id=item.materialized_item_id,
        created_at=item.created_at,
    )


def _draft_order_response(result: DraftReceiptPurchaseOrderResult) -> ReceiptDraftOrderResponse:
    return ReceiptDraftOrderResponse(
        purchase_order_id=result.purchase_order_id,
        po_number=result.po_number,
        created=result.created,
        invoice_date=result.invoice_date,
        blocking_codes=list(result.blocking_codes),
        review_codes=list(result.review_codes),
        total_weight_kg=result.total_weight_kg,
        estimated_iva=result.estimated_iva,
        sack_suggestion=(
            None
            if result.sack_suggestion is None
            else SackSuggestionResponse(
                sack_weight_kg=result.sack_suggestion.sack_weight_kg,
                units=result.sack_suggestion.units,
                weight_kg=result.sack_suggestion.weight_kg,
            )
        ),
        reconciliation=(
            None
            if result.reconciliation is None
            else ReceiptReconciliationSummaryResponse(
                lines_sum=result.reconciliation.lines_sum,
                printed_base=result.reconciliation.printed_base,
                printed_iva=result.reconciliation.printed_iva,
                printed_payable=result.reconciliation.printed_payable,
                printed_additive=result.reconciliation.printed_additive,
                printed_subtractive=result.reconciliation.printed_subtractive,
                printed_units=result.reconciliation.printed_units,
                lines_units=result.reconciliation.lines_units,
                printed_weight_kg=result.reconciliation.printed_weight_kg,
                lines_weight_kg=result.reconciliation.lines_weight_kg,
                money_delta=result.reconciliation.money_delta,
                used_manual_totals=result.reconciliation.used_manual_totals,
            )
        ),
        lines=[
            ReceiptDraftLineResponse(
                description=line.description,
                quantity=line.quantity,
                unit_cost=line.unit_cost,
                matched_item_id=line.matched_item_id,
                included=line.included,
                reason=line.reason,
                qty_uom=line.qty_uom,
                suggested_item_class=line.suggested_item_class,
                suggested_sack_weight=line.suggested_sack_weight,
                total_weight_kg=line.total_weight_kg,
                price_note=line.price_note,
                production_stage=line.production_stage,
                discount_percent=line.discount_percent,
                iva_percent=line.iva_percent,
            )
            for line in result.lines
        ],
        pending_products=[_pending_product_response(item) for item in result.pending_products],
    )


def _decode_pdf(content_base64: str) -> bytes:
    try:
        return base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidReceiptPdfError("Receipt content is not valid base64") from exc


@router.post(
    "/receipt-imports",
    response_model=ReceiptImportResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_receipt_import(
    body: CreateReceiptImportRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateReceiptImportHandler, Depends(get_create_receipt_import_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptImportResponse | JSONResponse:
    """Open an uploaded draft for a supplier, site, and barn (Idempotency-Key required)."""

    def execute() -> tuple[int, ReceiptImportResponse]:
        result = handler.handle(
            context=context,
            command=CreateReceiptImportCommand(
                supplier_id=body.supplier_id,
                destination_site_id=body.destination_site_id,
                destination_barn_id=body.destination_barn_id,
                intake_context=body.intake_context,
                destination_bin_id=body.destination_bin_id,
            ),
        )
        return status.HTTP_201_CREATED, _import_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get(
    "/receipt-ai-assist/detached-feedback",
    response_model=ReceiptAiAssistDetachedFeedbackListResponse,
)
def list_detached_receipt_ai_assist_feedback(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListDetachedReceiptAiAssistFeedbackHandler,
        Depends(get_list_detached_receipt_ai_assist_feedback_handler),
    ],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: Annotated[str | None, Query()] = None,
) -> ReceiptAiAssistDetachedFeedbackListResponse:
    """List AI-assist votes kept after their receipt import was deleted (tuning review)."""
    page = handler.handle(context=context, page=PageRequest(limit=limit, cursor=cursor))
    return ReceiptAiAssistDetachedFeedbackListResponse(
        items=[_feedback_response(item) for item in page.items],
        next_cursor=page.next_cursor,
    )


@router.get(
    "/receipt-ai-assist/detached-feedback/export",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {
                "text/csv": {
                    "schema": {"type": "string", "format": "binary"},
                }
            },
            "description": "CSV attachment",
        },
        403: {"description": "Forbidden"},
    },
)
def export_detached_receipt_ai_assist_feedback(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ExportDetachedReceiptAiAssistFeedbackHandler,
        Depends(get_export_detached_receipt_ai_assist_feedback_handler),
    ],
) -> StreamingResponse:
    """Stream CSV of detached AI-assist votes (tenant administrator, up to 20_000 rows)."""
    filename = handler.export_filename(context=context)
    return StreamingResponse(
        handler.iter_csv(context=context),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.patch(
    "/receipt-ai-assist/detached-feedback/{feedback_id}",
    response_model=ReceiptAiAssistFeedbackResponse,
    status_code=status.HTTP_200_OK,
)
def update_detached_receipt_ai_assist_feedback(  # pylint: disable=too-many-positional-arguments
    feedback_id: UUID,
    body: UpdateDetachedReceiptAiAssistFeedbackBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        UpdateDetachedReceiptAiAssistFeedbackHandler,
        Depends(get_update_detached_receipt_ai_assist_feedback_handler),
    ],
    session: Annotated[Session, Depends(get_tenant_db_session)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptAiAssistFeedbackResponse | JSONResponse:
    """Correct vote/reason on a detached AI-assist feedback row (receipts.write)."""

    def execute() -> tuple[int, ReceiptAiAssistFeedbackResponse]:
        item = handler.handle(
            context=context,
            command=UpdateDetachedReceiptAiAssistFeedbackCommand(
                feedback_id=feedback_id,
                vote=body.vote,
                reason=body.reason,
                parser_miss=body.parser_miss,
            ),
        )
        if session.in_transaction():
            session.commit()
        return status.HTTP_200_OK, _feedback_response(item)

    return gate.run(
        payload={
            "feedback_id": str(feedback_id),
            "action": "detached_ai_assist_feedback_update",
            **body.model_dump(mode="json"),
        },
        execute=execute,
    )


@router.get("/receipt-imports", response_model=ReceiptImportListResponse)
def list_receipt_imports(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListReceiptImportsHandler, Depends(get_list_receipt_imports_handler)],
    limit: Annotated[int, Query(ge=1, le=50)] = 50,
) -> ReceiptImportListResponse:
    """List stored receipt PDFs the caller may open. Lines load on the detail route."""
    items = handler.handle(context=context, limit=limit)
    return ReceiptImportListResponse(items=[_import_response(item) for item in items])


@router.get(
    "/receipt-imports/{receipt_import_id}/purchase-order",
    response_model=ReceiptDraftOrderResponse,
)
def preview_receipt_purchase_order(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DraftReceiptPurchaseOrderHandler, Depends(get_draft_receipt_purchase_order_handler)],
    total_weight_kg: Annotated[Decimal | None, Query(gt=0, le=MAX_DELIVERY_WEIGHT_KG)] = None,
    confirmed_sack_weight_kg: Annotated[Decimal | None, Query(gt=0, le=1000)] = None,
) -> ReceiptDraftOrderResponse:
    """Return the parse report and any order already opened. Does not create one.

    ``total_weight_kg`` is the delivery weight the user entered. It lets the report suggest that rows
    with no unit are sacks. ``confirmed_sack_weight_kg`` applies the size the user confirmed.
    """
    result = handler.handle(
        context=context,
        receipt_import_id=receipt_import_id,
        commit=False,
        total_weight_kg=total_weight_kg,
        confirmed_sack_kg=confirmed_sack_weight_kg,
    )
    return _draft_order_response(result)


def _manual_totals_override(request: DraftReceiptPurchaseOrderRequestBody) -> ManualTotalsOverride | None:
    if request.manual_totals is None:
        return None
    override = ManualTotalsOverride(
        merchandise_base=request.manual_totals.merchandise_base,
        iva=request.manual_totals.iva,
        payable=request.manual_totals.payable,
        subtractive=request.manual_totals.subtractive,
    )
    return override if override.has_values() else None


def _line_corrections(request: DraftReceiptPurchaseOrderRequestBody) -> tuple[LineCorrection, ...]:
    return tuple(
        LineCorrection(
            line_index=item.line_index,
            quantity=item.quantity,
            unit_cost=item.unit_cost,
            discount_percent=item.discount_percent,
            iva_percent=item.iva_percent,
        )
        for item in request.line_corrections
    )


def _manual_lines(request: DraftReceiptPurchaseOrderRequestBody) -> tuple[ManualReceiptLine, ...]:
    return tuple(
        ManualReceiptLine(
            item_id=item.item_id,
            description=item.description,
            quantity=item.quantity,
            unit_cost=item.unit_cost,
            discount_percent=item.discount_percent,
            iva_percent=item.iva_percent,
        )
        for item in request.manual_lines
    )


@router.post(
    "/receipt-imports/{receipt_import_id}/purchase-order/preview",
    response_model=ReceiptDraftOrderResponse,
)
def preview_receipt_purchase_order_with_corrections(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DraftReceiptPurchaseOrderHandler, Depends(get_draft_receipt_purchase_order_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    body: DraftReceiptPurchaseOrderRequestBody | None = None,
) -> ReceiptDraftOrderResponse | JSONResponse:
    """Re-run totals reconciliation with optional manual totals and line corrections. Does not open a PO."""
    request = body or DraftReceiptPurchaseOrderRequestBody()
    manual_totals = _manual_totals_override(request)
    corrections = _line_corrections(request)
    manual_lines = _manual_lines(request)

    def execute() -> tuple[int, ReceiptDraftOrderResponse]:
        result = handler.handle(
            context=context,
            receipt_import_id=receipt_import_id,
            commit=False,
            invoice_date=request.invoice_date,
            supplier_invoice_ref=request.supplier_invoice_ref,
            total_weight_kg=request.total_weight_kg,
            confirmed_sack_kg=request.confirmed_sack_weight_kg,
            manual_totals=manual_totals,
            line_corrections=corrections,
            manual_lines=manual_lines,
        )
        return status.HTTP_200_OK, _draft_order_response(result)

    return gate.run(
        payload={
            "receipt_import_id": str(receipt_import_id),
            "commit": False,
            "invoice_date": request.invoice_date.isoformat() if request.invoice_date else None,
            "supplier_invoice_ref": request.supplier_invoice_ref,
            "total_weight_kg": str(request.total_weight_kg) if request.total_weight_kg is not None else None,
            "confirmed_sack_weight_kg": (
                str(request.confirmed_sack_weight_kg) if request.confirmed_sack_weight_kg is not None else None
            ),
            "manual_totals": (
                None
                if manual_totals is None
                else {
                    "merchandise_base": (
                        str(manual_totals.merchandise_base) if manual_totals.merchandise_base is not None else None
                    ),
                    "iva": str(manual_totals.iva) if manual_totals.iva is not None else None,
                    "payable": str(manual_totals.payable) if manual_totals.payable is not None else None,
                    "subtractive": str(manual_totals.subtractive) if manual_totals.subtractive is not None else None,
                }
            ),
            "line_corrections": [
                {
                    "line_index": corr.line_index,
                    "quantity": str(corr.quantity) if corr.quantity is not None else None,
                    "unit_cost": str(corr.unit_cost) if corr.unit_cost is not None else None,
                    "discount_percent": str(corr.discount_percent) if corr.discount_percent is not None else None,
                    "iva_percent": str(corr.iva_percent) if corr.iva_percent is not None else None,
                }
                for corr in corrections
            ],
            "manual_lines": [
                {
                    "item_id": str(line.item_id) if line.item_id is not None else None,
                    "description": line.description,
                    "quantity": str(line.quantity),
                    "unit_cost": str(line.unit_cost),
                    "discount_percent": str(line.discount_percent),
                    "iva_percent": str(line.iva_percent),
                }
                for line in manual_lines
            ],
        },
        execute=execute,
    )


@router.post(
    "/receipt-imports/{receipt_import_id}/purchase-order",
    response_model=ReceiptDraftOrderResponse,
)
def draft_receipt_purchase_order(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DraftReceiptPurchaseOrderHandler, Depends(get_draft_receipt_purchase_order_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    body: DraftReceiptPurchaseOrderRequestBody | None = None,
) -> ReceiptDraftOrderResponse | JSONResponse:
    """Open one unconfirmed purchase order from parsed lines. Does not receive stock."""
    request = body or DraftReceiptPurchaseOrderRequestBody()
    manual_totals = _manual_totals_override(request)
    corrections = _line_corrections(request)
    manual_lines = _manual_lines(request)

    def execute() -> tuple[int, ReceiptDraftOrderResponse]:
        result = handler.handle(
            context=context,
            receipt_import_id=receipt_import_id,
            invoice_date=request.invoice_date,
            supplier_invoice_ref=request.supplier_invoice_ref,
            total_weight_kg=request.total_weight_kg,
            confirmed_sack_kg=request.confirmed_sack_weight_kg,
            manual_totals=manual_totals,
            line_corrections=corrections,
            manual_lines=manual_lines,
        )
        status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
        return status_code, _draft_order_response(result)

    return gate.run(
        payload={
            "receipt_import_id": str(receipt_import_id),
            "invoice_date": request.invoice_date.isoformat() if request.invoice_date else None,
            "supplier_invoice_ref": request.supplier_invoice_ref,
            "total_weight_kg": str(request.total_weight_kg) if request.total_weight_kg is not None else None,
            "confirmed_sack_weight_kg": (
                str(request.confirmed_sack_weight_kg) if request.confirmed_sack_weight_kg is not None else None
            ),
            "manual_totals": (
                None
                if manual_totals is None
                else {
                    "merchandise_base": (
                        str(manual_totals.merchandise_base) if manual_totals.merchandise_base is not None else None
                    ),
                    "iva": str(manual_totals.iva) if manual_totals.iva is not None else None,
                    "payable": str(manual_totals.payable) if manual_totals.payable is not None else None,
                    "subtractive": str(manual_totals.subtractive) if manual_totals.subtractive is not None else None,
                }
            ),
            "line_corrections": [
                {
                    "line_index": corr.line_index,
                    "quantity": str(corr.quantity) if corr.quantity is not None else None,
                    "unit_cost": str(corr.unit_cost) if corr.unit_cost is not None else None,
                    "discount_percent": str(corr.discount_percent) if corr.discount_percent is not None else None,
                    "iva_percent": str(corr.iva_percent) if corr.iva_percent is not None else None,
                }
                for corr in corrections
            ],
            "manual_lines": [
                {
                    "item_id": str(line.item_id) if line.item_id is not None else None,
                    "description": line.description,
                    "quantity": str(line.quantity),
                    "unit_cost": str(line.unit_cost),
                    "discount_percent": str(line.discount_percent),
                    "iva_percent": str(line.iva_percent),
                }
                for line in manual_lines
            ],
        },
        execute=execute,
    )


@router.post(
    "/receipt-imports/{receipt_import_id}/catalog-lines",
    response_model=ProvisionReceiptCatalogResponse,
)
def provision_receipt_catalog(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ProvisionReceiptCatalogHandler, Depends(get_provision_receipt_catalog_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    body: ProvisionReceiptCatalogRequestBody | None = None,
) -> ProvisionReceiptCatalogResponse | JSONResponse:
    """Create missing reference products and supplier items for unmatched parse rows.

    With ``line_index`` only that row is registered; ``reference_product_id`` links it to an
    existing product and ``item_name`` replaces the name read from the PDF. A draft order
    already opened for the PDF gains the newly matched rows.
    """
    scope = body or ProvisionReceiptCatalogRequestBody()

    def execute() -> tuple[int, ProvisionReceiptCatalogResponse]:
        result = handler.handle_for_import(
            context=context,
            receipt_import_id=receipt_import_id,
            line_index=scope.line_index,
            reference_product_id=scope.reference_product_id,
            item_name=scope.item_name,
            item_class=scope.item_class,
            base_uom=scope.base_uom,
            sack_weight=scope.sack_weight,
            bulk_density=scope.bulk_density,
            confirmed_sack_kg=scope.confirmed_sack_weight_kg,
        )
        body = ProvisionReceiptCatalogResponse(
            products_created=result.products_created,
            items_created=result.items_created,
            products_reused=result.products_reused,
            items_reused=result.items_reused,
            lines_registered=result.lines_registered,
            registered_names=list(result.names.registered),
            created_product_names=list(result.names.created_products),
            reused_product_names=list(result.names.reused_products),
        )
        return status.HTTP_200_OK, body

    payload = {
        "receipt_import_id": str(receipt_import_id),
        "action": "catalog-lines",
        **scope.model_dump(mode="json"),
    }
    return gate.run(payload=payload, execute=execute)


@router.post(
    "/receipt-imports/{receipt_import_id}/pending-products",
    response_model=PendingProductProposalResponse,
    status_code=status.HTTP_201_CREATED,
)
def stage_receipt_pending_product(
    receipt_import_id: UUID,
    body: StageReceiptPendingProductRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        StageReceiptPendingProductHandler,
        Depends(get_stage_receipt_pending_product_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PendingProductProposalResponse | JSONResponse:
    """Stage a new catalog product proposal on an unmatched receipt line (materialized on PO approval)."""

    def execute() -> tuple[int, PendingProductProposalResponse]:
        saved = handler.handle(
            context=context,
            command=StageReceiptPendingProductCommand(
                receipt_import_id=receipt_import_id,
                line_index=body.line_index,
                name=body.name,
                item_class=body.item_class,
                base_uom=body.base_uom,
                sack_weight=body.sack_weight,
                bulk_density=body.bulk_density,
                requires_vfd=body.requires_vfd,
                withdrawal_days=body.withdrawal_days,
                storage_condition=body.storage_condition,
                active_ingredient=body.active_ingredient,
                raw_text=body.raw_text,
                confirmed_sack_kg=body.confirmed_sack_weight_kg,
            ),
        )
        return status.HTTP_201_CREATED, _pending_product_response(saved)

    payload = {
        "receipt_import_id": str(receipt_import_id),
        "action": "stage-pending-product",
        **body.model_dump(mode="json"),
    }
    return gate.run(payload=payload, execute=execute)


@router.delete(
    "/receipt-imports/{receipt_import_id}/pending-products/{proposal_id}",
    response_model=DeletedPendingProductResponse,
)
def delete_receipt_pending_product(
    receipt_import_id: UUID,
    proposal_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        DeleteReceiptPendingProductHandler,
        Depends(get_delete_receipt_pending_product_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> DeletedPendingProductResponse | JSONResponse:
    """Remove a staged pending product proposal while the PO is unconfirmed."""

    def execute() -> tuple[int, DeletedPendingProductResponse]:
        deleted = handler.handle(
            context=context,
            receipt_import_id=receipt_import_id,
            proposal_id=proposal_id,
        )
        return status.HTTP_200_OK, DeletedPendingProductResponse(deleted=deleted)

    payload = {
        "receipt_import_id": str(receipt_import_id),
        "proposal_id": str(proposal_id),
        "action": "delete-pending-product",
    }
    return gate.run(payload=payload, execute=execute)


@router.get("/receipt-imports/{receipt_import_id}", response_model=ReceiptImportResponse)
def get_receipt_import(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetReceiptImportHandler, Depends(get_get_receipt_import_handler)],
) -> ReceiptImportResponse:
    """Return one import for an inventory manager at its destination site."""
    result = handler.handle(context=context, receipt_import_id=receipt_import_id)
    return _import_response(result)


@router.put("/receipt-imports/{receipt_import_id}/document", response_model=ReceiptImportResponse)
def attach_receipt_document(
    receipt_import_id: UUID,
    body: AttachReceiptDocumentRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[AttachReceiptDocumentHandler, Depends(get_attach_receipt_document_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptImportResponse | JSONResponse:
    """Store the original PDF and queue extraction. Does not post stock (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "receipt_import_id": str(receipt_import_id)}

    def execute() -> tuple[int, ReceiptImportResponse]:
        result = handler.handle(
            context=context,
            command=AttachReceiptDocumentCommand(
                receipt_import_id=receipt_import_id,
                filename=body.filename,
                content=_decode_pdf(body.content_base64),
            ),
        )
        return status.HTTP_200_OK, _import_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post("/receipt-imports/{receipt_import_id}/extract", response_model=ReceiptImportResponse)
def request_receipt_extraction(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[RequestExtractionHandler, Depends(get_request_receipt_extraction_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptImportResponse | JSONResponse:
    """Queue another read of the stored PDF. Does not post stock (Idempotency-Key required)."""
    payload = {"receipt_import_id": str(receipt_import_id)}

    def execute() -> tuple[int, ReceiptImportResponse]:
        result = handler.handle(context=context, receipt_import_id=receipt_import_id)
        return status.HTTP_200_OK, _import_response(result)

    return gate.run(payload=payload, execute=execute)


@router.get(
    "/receipt-imports/{receipt_import_id}/document/content",
    response_model=ReceiptDocumentContentResponse,
)
def get_receipt_document_content(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetReceiptDocumentContentHandler, Depends(get_get_receipt_document_content_handler)],
) -> ReceiptDocumentContentResponse:
    """Return the original PDF for an inventory manager at the destination site."""
    document, content = handler.handle(context=context, receipt_import_id=receipt_import_id)
    return ReceiptDocumentContentResponse(
        bundle_id=document.bundle_id,
        mime_type=document.mime_type,
        original_filename=document.original_filename,
        content_base64=base64.b64encode(content).decode("ascii"),
    )


@router.post("/receipt-imports/{receipt_import_id}/cancel", response_model=ReceiptImportResponse)
def cancel_receipt_import(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CancelReceiptImportHandler, Depends(get_cancel_receipt_import_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptImportResponse | JSONResponse:
    """Cancel an import that has not been finalized (Idempotency-Key required)."""
    payload = {"receipt_import_id": str(receipt_import_id), "action": "cancel"}

    def execute() -> tuple[int, ReceiptImportResponse]:
        result = handler.handle(context=context, receipt_import_id=receipt_import_id)
        return status.HTTP_200_OK, _import_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post("/receipt-imports/{receipt_import_id}/reopen", response_model=ReceiptImportResponse)
def reopen_receipt_import(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ReopenReceiptImportHandler, Depends(get_reopen_receipt_import_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptImportResponse | JSONResponse:
    """Reopen approver-cancelled evidence for another Load-PO cycle (Idempotency-Key required)."""
    payload = {"receipt_import_id": str(receipt_import_id), "action": "reopen"}

    def execute() -> tuple[int, ReceiptImportResponse]:
        result = handler.handle(context=context, receipt_import_id=receipt_import_id)
        return status.HTTP_200_OK, _import_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post("/receipt-imports/{receipt_import_id}/supplier", response_model=ReceiptImportResponse)
def change_receipt_supplier(
    receipt_import_id: UUID,
    body: ChangeReceiptSupplierRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ChangeReceiptSupplierHandler, Depends(get_change_receipt_supplier_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptImportResponse | JSONResponse:
    """Move a receipt still in review, and its unconfirmed order, to another supplier."""

    def execute() -> tuple[int, ReceiptImportResponse]:
        result = handler.handle(
            context=context,
            receipt_import_id=receipt_import_id,
            supplier_id=body.supplier_id,
        )
        return status.HTTP_200_OK, _import_response(result)

    return gate.run(
        payload={"receipt_import_id": str(receipt_import_id), **body.model_dump(mode="json")},
        execute=execute,
    )


@router.post("/receipt-imports/{receipt_import_id}/destination", response_model=ReceiptImportResponse)
def change_receipt_destination(
    receipt_import_id: UUID,
    body: ChangeReceiptDestinationRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ChangeReceiptDestinationHandler, Depends(get_change_receipt_destination_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptImportResponse | JSONResponse:
    """Move a receipt still in review, and its unconfirmed order, to another site/barn."""

    def execute() -> tuple[int, ReceiptImportResponse]:
        result = handler.handle(
            context=context,
            receipt_import_id=receipt_import_id,
            destination_site_id=body.destination_site_id,
            destination_barn_id=body.destination_barn_id,
            destination_bin_id=body.destination_bin_id,
        )
        return status.HTTP_200_OK, _import_response(result)

    return gate.run(
        payload={"receipt_import_id": str(receipt_import_id), **body.model_dump(mode="json")},
        execute=execute,
    )


@router.get(
    "/receipt-imports/{receipt_import_id}/eligible-bins",
    response_model=EligibleReceiptBinListResponse,
)
def list_eligible_receipt_bins(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListEligibleReceiptBinsHandler, Depends(get_list_eligible_receipt_bins_handler)],
    barn_id: Annotated[UUID | None, Query()] = None,
) -> EligibleReceiptBinListResponse:
    """List mode-filtered destination bins allowed for this receipt import."""
    bins = handler.handle(
        context=context,
        receipt_import_id=receipt_import_id,
        barn_id=barn_id,
    )
    return EligibleReceiptBinListResponse(
        items=[
            EligibleReceiptBinResponse(
                bin_id=row.bin_id,
                bin_code=row.bin_code,
                bin_name=row.bin_name,
                pen_id=row.pen_id,
                barn_id=row.barn_id,
                barn_name=row.barn_name,
                storage_kind=row.storage_kind,
                effective_feed_storage_mode=row.effective_feed_storage_mode,
                capacity_quantity=row.capacity_quantity,
                capacity_uom=row.capacity_uom,
            )
            for row in bins
        ]
    )


@router.post("/receipt-imports/{receipt_import_id}/ai-assist", response_model=ReceiptAiAssistResponse)
def ai_assist_receipt_import(
    receipt_import_id: UUID,
    request: Request,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[TriageReceiptImportHandler, Depends(get_triage_receipt_import_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptAiAssistResponse | JSONResponse:
    """User-triggered AI line classification & DEC-RI-5 review hints (never finalizes)."""
    require_ai_inference_budget(
        request=request,
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        route="receipt-ai-assist",
    )

    def execute() -> tuple[int, ReceiptAiAssistResponse]:
        result = handler.handle(context=context, receipt_import_id=receipt_import_id)
        return status.HTTP_200_OK, ReceiptAiAssistResponse(
            receipt_import_id=result.receipt_import_id,
            source=result.source,
            degraded=result.degraded,
            degraded_reason=result.degraded_reason,
            lines_evaluated=result.lines_evaluated,
            lines=[
                ReceiptAiAssistLineResponse(
                    line_index=line.line_index,
                    page_number=line.page_number,
                    raw_text=line.raw_text,
                    kind=line.kind,
                    kind_confidence=line.kind_confidence,
                    suggested_item_id=line.suggested_item_id,
                    suggested_item_name=line.suggested_item_name,
                    suggested_reference_product_id=line.suggested_reference_product_id,
                    match_confidence=line.match_confidence,
                    requires_medical_compliance_review=line.requires_medical_compliance_review,
                    medical_compliance_score=line.medical_compliance_score,
                    parser_miss=line.parser_miss,
                    pending_new_product=line.pending_new_product,
                    suggested_item_class=line.suggested_item_class,
                    suggested_uom=line.suggested_uom,
                    suggested_sack_weight=line.suggested_sack_weight,
                    near_matches=[
                        ReceiptAiCatalogNearMatchResponse(
                            item_id=m.item_id,
                            name=m.name,
                            score=m.score,
                            reference_product_id=m.reference_product_id,
                        )
                        for m in line.near_matches
                    ],
                )
                for line in result.lines
            ],
            latency_ms=result.latency_ms,
        )

    return gate.run(
        payload={"receipt_import_id": str(receipt_import_id), "action": "ai_assist"},
        execute=execute,
    )


def _feedback_response(item: object) -> ReceiptAiAssistFeedbackResponse:
    return ReceiptAiAssistFeedbackResponse.model_validate(item, from_attributes=True)


@router.post(
    "/receipt-imports/{receipt_import_id}/ai-assist/feedback",
    response_model=ReceiptAiAssistFeedbackResponse,
    status_code=status.HTTP_200_OK,
)
def submit_receipt_ai_assist_feedback(  # pylint: disable=too-many-positional-arguments
    receipt_import_id: UUID,
    body: ReceiptAiAssistFeedbackRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        SubmitReceiptAiAssistFeedbackHandler,
        Depends(get_submit_receipt_ai_assist_feedback_handler),
    ],
    session: Annotated[Session, Depends(get_tenant_db_session)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceiptAiAssistFeedbackResponse | JSONResponse:
    """Upsert thumbs up/down on one assist line for later tuning review."""

    def execute() -> tuple[int, ReceiptAiAssistFeedbackResponse]:
        item = handler.handle(
            context=context,
            command=SubmitReceiptAiAssistFeedbackCommand(
                receipt_import_id=receipt_import_id,
                line_index=body.line_index,
                page_number=body.page_number,
                raw_text=body.raw_text,
                kind_shown=body.kind_shown,
                vote=body.vote,
                assist_source=body.assist_source,
                parser_miss=body.parser_miss,
                reason=body.reason,
                chosen_catalog_name=body.chosen_catalog_name,
            ),
        )
        # Tenant session dependency closes without auto-commit; persist the upsert.
        if session.in_transaction():
            session.commit()
        return status.HTTP_200_OK, _feedback_response(item)

    return gate.run(
        payload={
            "receipt_import_id": str(receipt_import_id),
            "action": "ai_assist_feedback",
            **body.model_dump(mode="json"),
        },
        execute=execute,
    )


@router.get(
    "/receipt-imports/{receipt_import_id}/ai-assist/feedback",
    response_model=ReceiptAiAssistFeedbackListResponse,
)
def list_receipt_ai_assist_feedback(
    receipt_import_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListReceiptAiAssistFeedbackHandler,
        Depends(get_list_receipt_ai_assist_feedback_handler),
    ],
) -> ReceiptAiAssistFeedbackListResponse:
    """List stored AI-assist votes for this import (store-and-review)."""
    items = handler.handle(context=context, receipt_import_id=receipt_import_id)
    return ReceiptAiAssistFeedbackListResponse(items=[_feedback_response(item) for item in items])
