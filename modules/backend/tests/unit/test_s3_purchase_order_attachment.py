"""Unit tests for S3-backed PO attachments (in-memory blob double + mocked Session)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.purchase_order_attachment import NewAttachment
from piggies_vetpharma_track.domain.procurement.errors import AttachmentNotFoundError
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportNotFoundError
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
    InMemoryObjectBlobStore,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_purchase_order_attachment import (
    S3BackedPurchaseOrderAttachmentRepository,
    po_attachment_object_key,
)


def _new(*, po_id, user_id, body: bytes) -> NewAttachment:
    return NewAttachment(
        purchase_order_id=po_id,
        filename="invoice.pdf",
        content_type="application/pdf",
        sha256=hashlib.sha256(body).hexdigest(),
        content=body,
        uploaded_by_user_id=user_id,
    )


def test_add_get_round_trip() -> None:
    session = MagicMock()
    session.info = {}
    blobs = InMemoryObjectBlobStore()
    repo = S3BackedPurchaseOrderAttachmentRepository(session, blobs)
    tenant_id = uuid4()
    po_id = uuid4()
    user_id = uuid4()
    body = b"%PDF-1.4 po-attach"

    meta = repo.add(tenant_id=tenant_id, attachment=_new(po_id=po_id, user_id=user_id, body=body))
    key = po_attachment_object_key(tenant_id=tenant_id, attachment_id=meta.attachment_id)
    assert blobs.get(key=key) == body
    added = session.add.call_args.args[0]
    assert added.content is None
    assert added.id == meta.attachment_id

    row = MagicMock()
    row.id = meta.attachment_id
    row.purchase_order_id = po_id
    row.filename = "invoice.pdf"
    row.content_type = "application/pdf"
    row.size_bytes = len(body)
    row.sha256 = meta.sha256
    row.uploaded_by_user_id = user_id
    row.created_at = datetime.now(UTC)
    row.content = None
    session.execute.return_value.scalar_one_or_none.return_value = row

    got = repo.get(tenant_id=tenant_id, purchase_order_id=po_id, attachment_id=meta.attachment_id)
    assert got.content == body
    assert got.metadata.sha256 == meta.sha256


def test_legacy_bytea_dual_read() -> None:
    session = MagicMock()
    body = b"%PDF-1.4 legacy-po"
    tenant_id = uuid4()
    po_id = uuid4()
    attachment_id = uuid4()
    row = MagicMock()
    row.id = attachment_id
    row.purchase_order_id = po_id
    row.filename = "x.pdf"
    row.content_type = "application/pdf"
    row.size_bytes = len(body)
    row.sha256 = hashlib.sha256(body).hexdigest()
    row.uploaded_by_user_id = None
    row.created_at = datetime.now(UTC)
    row.content = body
    session.execute.return_value.scalar_one_or_none.return_value = row
    repo = S3BackedPurchaseOrderAttachmentRepository(session, InMemoryObjectBlobStore())
    got = repo.get(tenant_id=tenant_id, purchase_order_id=po_id, attachment_id=attachment_id)
    assert got.content == body


def test_legacy_bytea_sha256_mismatch_fails_closed() -> None:
    session = MagicMock()
    row = MagicMock()
    row.id = uuid4()
    row.purchase_order_id = uuid4()
    row.filename = "x.pdf"
    row.content_type = "application/pdf"
    row.size_bytes = 3
    row.sha256 = "0" * 64
    row.uploaded_by_user_id = None
    row.created_at = datetime.now(UTC)
    row.content = b"bad"
    session.execute.return_value.scalar_one_or_none.return_value = row
    repo = S3BackedPurchaseOrderAttachmentRepository(session, InMemoryObjectBlobStore())
    with pytest.raises(AttachmentNotFoundError):
        repo.get(tenant_id=uuid4(), purchase_order_id=row.purchase_order_id, attachment_id=row.id)


def test_delete_removes_blob() -> None:
    session = MagicMock()
    session.info = {}
    blobs = InMemoryObjectBlobStore()
    tenant_id = uuid4()
    po_id = uuid4()
    attachment_id = uuid4()
    key = po_attachment_object_key(tenant_id=tenant_id, attachment_id=attachment_id)
    blobs.put(key=key, body=b"%PDF-x", content_type="application/pdf", sha256="ab")
    row = MagicMock()
    row.id = attachment_id
    session.execute.return_value.scalar_one_or_none.return_value = row
    S3BackedPurchaseOrderAttachmentRepository(session, blobs).delete(
        tenant_id=tenant_id,
        purchase_order_id=po_id,
        attachment_id=attachment_id,
    )
    session.delete.assert_called_once_with(row)
    with pytest.raises(ReceiptImportNotFoundError):
        blobs.get(key=key)
