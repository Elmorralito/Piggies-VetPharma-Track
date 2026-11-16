"""SQLAlchemy adapter for purchase-order attachments (bytes deferred on list)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from piggies_vetpharma_track.application.ports.purchase_order_attachment import (
    AttachmentContent,
    AttachmentMetadata,
    NewAttachment,
)
from piggies_vetpharma_track.domain.procurement.errors import AttachmentNotFoundError
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import PurchaseOrderAttachment


def _metadata(row: PurchaseOrderAttachment) -> AttachmentMetadata:
    return AttachmentMetadata(
        attachment_id=row.id,
        purchase_order_id=row.purchase_order_id,
        filename=row.filename,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        sha256=row.sha256,
        uploaded_by_user_id=row.uploaded_by_user_id,
        created_at=row.created_at,
    )


class SqlAlchemyPurchaseOrderAttachmentRepository:
    """Read/write ``purchase_order_attachment`` rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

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
        """function add."""
        row = PurchaseOrderAttachment(
            tenant_id=tenant_id,
            purchase_order_id=attachment.purchase_order_id,
            filename=attachment.filename,
            content_type=attachment.content_type,
            size_bytes=len(attachment.content),
            sha256=attachment.sha256,
            content=attachment.content,
            uploaded_by_user_id=attachment.uploaded_by_user_id,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row, attribute_names=["id", "created_at"])
        return _metadata(row)

    def list_for_purchase_order(self, *, tenant_id: UUID, purchase_order_id: UUID) -> tuple[AttachmentMetadata, ...]:
        """function list_for_purchase_order."""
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
        """function get."""
        row = self._load(
            tenant_id=tenant_id,
            purchase_order_id=purchase_order_id,
            attachment_id=attachment_id,
            with_content=True,
        )
        if row.content is None:
            # S3-only row; use S3BackedPurchaseOrderAttachmentRepository when backend=s3.
            raise AttachmentNotFoundError()
        return AttachmentContent(metadata=_metadata(row), content=bytes(row.content))

    def delete(self, *, tenant_id: UUID, purchase_order_id: UUID, attachment_id: UUID) -> None:
        """function delete."""
        row = self._load(tenant_id=tenant_id, purchase_order_id=purchase_order_id, attachment_id=attachment_id)
        self._session.delete(row)
        self._session.flush()
