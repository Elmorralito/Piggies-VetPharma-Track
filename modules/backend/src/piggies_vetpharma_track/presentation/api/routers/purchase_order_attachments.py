"""Purchase-order receipt / invoice attachment HTTP routes."""

from __future__ import annotations

import base64
import binascii
import hashlib
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.purchase_order_attachment import AttachmentMetadata
from piggies_vetpharma_track.application.use_cases.manage_purchase_order_attachments import (
    DeletePurchaseOrderAttachmentHandler,
    GetPurchaseOrderAttachmentHandler,
    ListPurchaseOrderAttachmentsHandler,
    PurchaseOrderAttachmentRef,
    UploadPurchaseOrderAttachmentCommand,
    UploadPurchaseOrderAttachmentHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.procurement.errors import InvalidAttachmentError
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_delete_purchase_order_attachment_handler,
    get_get_purchase_order_attachment_handler,
    get_idempotency_gate,
    get_list_purchase_order_attachments_handler,
    get_upload_purchase_order_attachment_handler,
    require_procurement_orders,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.purchase_order_attachment import (
    AttachmentContentResponse,
    AttachmentDeletedResponse,
    AttachmentListResponse,
    AttachmentResponse,
    UploadAttachmentRequestBody,
)

router = APIRouter(
    prefix="/v1/procurement/purchase-orders/{purchase_order_id}/attachments",
    tags=["procurement"],
    dependencies=[Depends(require_procurement_orders)],
)


def _to_response(metadata: AttachmentMetadata) -> AttachmentResponse:
    return AttachmentResponse(
        attachment_id=metadata.attachment_id,
        purchase_order_id=metadata.purchase_order_id,
        filename=metadata.filename,
        content_type=metadata.content_type,
        size_bytes=metadata.size_bytes,
        sha256=metadata.sha256,
        uploaded_by_user_id=metadata.uploaded_by_user_id,
        created_at=metadata.created_at,
    )


def _decode(content_base64: str) -> bytes:
    try:
        return base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidAttachmentError("Attachment content is not valid base64") from exc


@router.get("", response_model=AttachmentListResponse)
def list_purchase_order_attachments(
    purchase_order_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListPurchaseOrderAttachmentsHandler,
        Depends(get_list_purchase_order_attachments_handler),
    ],
) -> AttachmentListResponse:
    """Receipt / invoice files attached to a purchase order."""
    items = handler.handle(context=context, purchase_order_id=purchase_order_id)
    return AttachmentListResponse(items=[_to_response(item) for item in items])


@router.post("", response_model=AttachmentResponse, status_code=status.HTTP_201_CREATED)
def upload_purchase_order_attachment(
    purchase_order_id: UUID,
    body: UploadAttachmentRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        UploadPurchaseOrderAttachmentHandler,
        Depends(get_upload_purchase_order_attachment_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> AttachmentResponse | JSONResponse:
    """Attach a PDF/JPEG/PNG/WebP (≤10 MiB) to a purchase order (Idempotency-Key required)."""
    content = _decode(body.content_base64)
    payload = {
        "purchase_order_id": str(purchase_order_id),
        "filename": body.filename,
        "sha256": hashlib.sha256(content).hexdigest(),
    }

    def execute() -> tuple[int, AttachmentResponse]:
        result = handler.handle(
            context=context,
            command=UploadPurchaseOrderAttachmentCommand(
                purchase_order_id=purchase_order_id,
                filename=body.filename,
                content=content,
            ),
        )
        return status.HTTP_201_CREATED, _to_response(result)

    return gate.run(payload=payload, execute=execute)


@router.get("/{attachment_id}", response_model=AttachmentContentResponse)
def get_purchase_order_attachment(
    purchase_order_id: UUID,
    attachment_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        GetPurchaseOrderAttachmentHandler,
        Depends(get_get_purchase_order_attachment_handler),
    ],
) -> AttachmentContentResponse:
    """Download one attachment (bytes as base64)."""
    result = handler.handle(
        context=context,
        command=PurchaseOrderAttachmentRef(purchase_order_id=purchase_order_id, attachment_id=attachment_id),
    )
    return AttachmentContentResponse(
        **_to_response(result.metadata).model_dump(),
        content_base64=base64.b64encode(result.content).decode("ascii"),
    )


@router.delete("/{attachment_id}", response_model=AttachmentDeletedResponse)
def delete_purchase_order_attachment(
    purchase_order_id: UUID,
    attachment_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        DeletePurchaseOrderAttachmentHandler,
        Depends(get_delete_purchase_order_attachment_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> AttachmentDeletedResponse | JSONResponse:
    """Remove an attachment (Idempotency-Key required)."""
    payload = {"purchase_order_id": str(purchase_order_id), "attachment_id": str(attachment_id)}

    def execute() -> tuple[int, AttachmentDeletedResponse]:
        ref = PurchaseOrderAttachmentRef(purchase_order_id=purchase_order_id, attachment_id=attachment_id)
        handler.handle(context=context, command=ref)
        return status.HTTP_200_OK, AttachmentDeletedResponse(attachment_id=attachment_id)

    return gate.run(payload=payload, execute=execute)
