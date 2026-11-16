"""S3-backed purchase-order attachments (metadata stays in Postgres).

Object keys are server-generated ``po/{tenant_id}/{attachment_id}``. New uploads
leave ``content`` NULL; dual-read serves legacy ``bytea`` until migrated.
"""

from __future__ import annotations

import hashlib
import logging
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from piggies_vetpharma_track.application.ports.purchase_order_attachment import (
    AttachmentContent,
    AttachmentMetadata,
    NewAttachment,
)
from piggies_vetpharma_track.domain.procurement.errors import AttachmentNotFoundError
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportNotFoundError
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import PurchaseOrderAttachment
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_attachment import (
    _metadata,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
    ObjectBlobStore,
    _ensure_s3_session_hooks,
)

logger = logging.getLogger(__name__)

_SESSION_ROLLBACK_KEYS = "_piggies_s3_rollback_keys"


def po_attachment_object_key(*, tenant_id: UUID, attachment_id: UUID) -> str:
    """Server-generated object key for a PO attachment."""
    return f"po/{tenant_id}/{attachment_id}"


class S3BackedPurchaseOrderAttachmentRepository:
    """``PurchaseOrderAttachmentRepository``: Postgres metadata + object-store bytes."""

    def __init__(self, session: Session, blobs: ObjectBlobStore) -> None:
        self._session = session
        self._blobs = blobs

    def _load(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        attachment_id: UUID,
        with_content: bool = False,
    ) -> PurchaseOrderAttachment:
        stmt = select(PurchaseOrderAttachment).where(
            PurchaseOrderAttachment.tenant_id == tenant_id,
            PurchaseOrderAttachment.purchase_order_id == purchase_order_id,
            PurchaseOrderAttachment.id == attachment_id,
        )
        if with_content:
            stmt = stmt.options(undefer(PurchaseOrderAttachment.content))
        row = self._session.execute(stmt).scalar_one_or_none()
        if row is None:
            raise AttachmentNotFoundError()
        return row

    def add(self, *, tenant_id: UUID, attachment: NewAttachment) -> AttachmentMetadata:
        """Put bytes in object storage and insert metadata with ``content`` NULL."""
        digest = hashlib.sha256(attachment.content).hexdigest()
        if digest != attachment.sha256:
            msg = "attachment sha256 does not match NewAttachment.sha256"
            raise ValueError(msg)
        attachment_id = uuid4()
        storage_key = po_attachment_object_key(tenant_id=tenant_id, attachment_id=attachment_id)
        self._blobs.put(
            key=storage_key,
            body=attachment.content,
            content_type=attachment.content_type,
            sha256=attachment.sha256,
        )
        _ensure_s3_session_hooks(self._session, self._blobs)
        pending: set[str] = self._session.info[_SESSION_ROLLBACK_KEYS]
        pending.add(storage_key)
        row = PurchaseOrderAttachment(
            tenant_id=tenant_id,
            id=attachment_id,
            purchase_order_id=attachment.purchase_order_id,
            filename=attachment.filename,
            content_type=attachment.content_type,
            size_bytes=len(attachment.content),
            sha256=attachment.sha256,
            content=None,
            uploaded_by_user_id=attachment.uploaded_by_user_id,
        )
        self._session.add(row)
        try:
            self._session.flush()
            self._session.refresh(row, attribute_names=["created_at"])
        except Exception:
            self._blobs.delete(key=storage_key)
            pending.discard(storage_key)
            raise
        return _metadata(row)

    def list_for_purchase_order(self, *, tenant_id: UUID, purchase_order_id: UUID) -> tuple[AttachmentMetadata, ...]:
        rows = self._session.execute(
            select(PurchaseOrderAttachment)
            .where(
                PurchaseOrderAttachment.tenant_id == tenant_id,
                PurchaseOrderAttachment.purchase_order_id == purchase_order_id,
            )
            .order_by(PurchaseOrderAttachment.created_at, PurchaseOrderAttachment.id)
        ).scalars()
        return tuple(_metadata(row) for row in rows)

    def get(self, *, tenant_id: UUID, purchase_order_id: UUID, attachment_id: UUID) -> AttachmentContent:
        row = self._load(
            tenant_id=tenant_id,
            purchase_order_id=purchase_order_id,
            attachment_id=attachment_id,
            with_content=True,
        )
        meta = _metadata(row)
        if row.content is not None:
            body = bytes(row.content)
            digest = hashlib.sha256(body).hexdigest()
            if digest != row.sha256:
                logger.error(
                    "legacy po attachment bytea sha256 mismatch attachment_id=%s",
                    attachment_id,
                )
                raise AttachmentNotFoundError()
            return AttachmentContent(metadata=meta, content=body)

        storage_key = po_attachment_object_key(tenant_id=tenant_id, attachment_id=attachment_id)
        try:
            body = self._blobs.get(key=storage_key)
        except ReceiptImportNotFoundError as exc:
            raise AttachmentNotFoundError() from exc
        digest = hashlib.sha256(body).hexdigest()
        if digest != row.sha256:
            logger.error(
                "object po attachment sha256 mismatch attachment_id=%s",
                attachment_id,
            )
            raise AttachmentNotFoundError()
        return AttachmentContent(metadata=meta, content=body)

    def delete(self, *, tenant_id: UUID, purchase_order_id: UUID, attachment_id: UUID) -> None:
        row = self._load(tenant_id=tenant_id, purchase_order_id=purchase_order_id, attachment_id=attachment_id)
        storage_key = po_attachment_object_key(tenant_id=tenant_id, attachment_id=attachment_id)
        self._session.delete(row)
        self._session.flush()
        self._blobs.delete(key=storage_key)
