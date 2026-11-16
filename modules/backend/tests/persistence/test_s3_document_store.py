"""Unit tests for the S3-backed DocumentStore (in-memory blob double + mocked Session)."""

from __future__ import annotations

import hashlib
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.receipt_intelligence import DocumentMetadata
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    DuplicateReceiptDocumentError,
    ReceiptImportNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
    InMemoryObjectBlobStore,
    S3BackedReceiptDocumentStore,
)


def _meta(*, user_id, pdf: bytes) -> DocumentMetadata:
    return DocumentMetadata(
        original_filename="r.pdf",
        mime_type="application/pdf",
        byte_size=len(pdf),
        page_count=1,
        sha256=hashlib.sha256(pdf).hexdigest(),
        uploaded_by_user_id=user_id,
    )


def test_put_open_round_trip() -> None:
    session = MagicMock()
    session.scalar.return_value = None
    blobs = InMemoryObjectBlobStore()
    documents = S3BackedReceiptDocumentStore(session, blobs)
    tenant_id = uuid4()
    user_id = uuid4()
    pdf = b"%PDF-1.4 test-bytes"
    stored = documents.put_pdf(tenant_id=tenant_id, content=pdf, metadata=_meta(user_id=user_id, pdf=pdf))
    assert stored.storage_key == f"ri/{tenant_id}/{stored.bundle_id}"
    assert blobs.get(key=stored.storage_key) == pdf
    added = session.add.call_args.args[0]
    assert added.content is None
    assert added.sha256 == stored.sha256

    row = MagicMock()
    row.content = None
    row.sha256 = stored.sha256
    row.storage_key = stored.storage_key
    session.scalar.return_value = row
    assert documents.open(tenant_id=tenant_id, storage_key=stored.storage_key) == pdf


def test_duplicate_checksum_denied() -> None:
    session = MagicMock()
    existing_id = uuid4()
    session.scalar.return_value = existing_id
    documents = S3BackedReceiptDocumentStore(session, InMemoryObjectBlobStore())
    pdf = b"%PDF-1.4 dup"
    with pytest.raises(DuplicateReceiptDocumentError):
        documents.put_pdf(
            tenant_id=uuid4(),
            content=pdf,
            metadata=_meta(user_id=uuid4(), pdf=pdf),
        )


def test_cross_tenant_key_denied() -> None:
    session = MagicMock()
    documents = S3BackedReceiptDocumentStore(session, InMemoryObjectBlobStore())
    tenant_id = uuid4()
    other = uuid4()
    key = f"ri/{tenant_id}/{uuid4()}"
    with pytest.raises(ReceiptImportNotFoundError):
        documents.open(tenant_id=other, storage_key=key)
    session.scalar.assert_not_called()


def test_legacy_bytea_dual_read() -> None:
    session = MagicMock()
    pdf = b"%PDF-1.4 legacy"
    tenant_id = uuid4()
    key = f"ri/{tenant_id}/{uuid4()}"
    row = MagicMock()
    row.content = pdf
    row.sha256 = hashlib.sha256(pdf).hexdigest()
    row.storage_key = key
    session.scalar.return_value = row
    documents = S3BackedReceiptDocumentStore(session, InMemoryObjectBlobStore())
    assert documents.open(tenant_id=tenant_id, storage_key=key) == pdf


def test_gzip_round_trip() -> None:
    blobs = InMemoryObjectBlobStore(compress=True)
    body = b"%PDF-1.4 compressed-ish"
    sha = hashlib.sha256(body).hexdigest()
    blobs.put(key="ri/t/b", body=body, content_type="application/pdf", sha256=sha)
    assert blobs.get(key="ri/t/b") == body


def test_open_sha256_mismatch_fails_closed() -> None:
    session = MagicMock()
    blobs = InMemoryObjectBlobStore()
    tenant_id = uuid4()
    key = f"ri/{tenant_id}/{uuid4()}"
    blobs.put(key=key, body=b"%PDF-tampered", content_type="application/pdf", sha256="deadbeef")
    row = MagicMock()
    row.content = None
    row.sha256 = "0" * 64
    row.storage_key = key
    session.scalar.return_value = row
    documents = S3BackedReceiptDocumentStore(session, blobs)
    with pytest.raises(ReceiptImportNotFoundError):
        documents.open(tenant_id=tenant_id, storage_key=key)
