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


def test_legacy_bytea_sha256_mismatch_fails_closed() -> None:
    session = MagicMock()
    tenant_id = uuid4()
    key = f"ri/{tenant_id}/{uuid4()}"
    row = MagicMock()
    row.content = b"%PDF-tampered-legacy"
    row.sha256 = "0" * 64
    row.storage_key = key
    session.scalar.return_value = row
    documents = S3BackedReceiptDocumentStore(session, InMemoryObjectBlobStore())
    with pytest.raises(ReceiptImportNotFoundError):
        documents.open(tenant_id=tenant_id, storage_key=key)


def test_gzip_round_trip() -> None:
    blobs = InMemoryObjectBlobStore(compress=True)
    body = b"%PDF-1.4 compressed-ish"
    sha = hashlib.sha256(body).hexdigest()
    blobs.put(key="ri/t/b", body=body, content_type="application/pdf", sha256=sha)
    assert blobs.get(key="ri/t/b") == body


def test_get_ignores_store_compress_flag() -> None:
    """Objects written with gzip stay readable when a later store has compress=false."""
    writer = InMemoryObjectBlobStore(compress=True)
    body = b"%PDF-1.4 compress-flag"
    sha = hashlib.sha256(body).hexdigest()
    writer.put(key="ri/t/b", body=body, content_type="application/pdf", sha256=sha)
    reader = InMemoryObjectBlobStore(compress=False)
    reader._objects = writer._objects  # noqa: SLF001 — share backing store
    assert reader.get(key="ri/t/b") == body


def test_s3_client_cache_reuses_instance(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from piggies_vetpharma_track.infrastructure.persistence.repositories import s3_document_store as mod

    mod.clear_s3_client_cache()
    created: list[object] = []

    def _fake_client(service: str, **kwargs: object) -> object:
        assert service == "s3"
        client = object()
        created.append(client)
        return client

    monkeypatch.setattr(
        "boto3.client",
        _fake_client,
        raising=False,
    )
    # build_s3_client imports boto3 locally — patch the module after first import path.
    import boto3

    monkeypatch.setattr(boto3, "client", _fake_client)
    a = mod.build_s3_client(region="us-east-2", access_key_id="AKIA", secret_access_key="secret")
    b = mod.build_s3_client(region="us-east-2", access_key_id="AKIA", secret_access_key="secret")
    assert a is b
    assert len(created) == 1
    mod.clear_s3_client_cache()
    c = mod.build_s3_client(region="us-east-2", access_key_id="AKIA", secret_access_key="secret")
    assert c is not a
    assert len(created) == 2


def test_delete_pdf_removes_blob() -> None:
    session = MagicMock()
    blobs = InMemoryObjectBlobStore()
    documents = S3BackedReceiptDocumentStore(session, blobs)
    tenant_id = uuid4()
    key = f"ri/{tenant_id}/{uuid4()}"
    blobs.put(key=key, body=b"%PDF-x", content_type="application/pdf", sha256="ab")
    documents.delete_pdf(tenant_id=tenant_id, storage_key=key)
    with pytest.raises(ReceiptImportNotFoundError):
        blobs.get(key=key)


def test_delete_pdf_ignores_cross_tenant_key() -> None:
    blobs = InMemoryObjectBlobStore()
    tenant_id = uuid4()
    key = f"ri/{tenant_id}/{uuid4()}"
    blobs.put(key=key, body=b"%PDF-x", content_type="application/pdf", sha256="ab")
    S3BackedReceiptDocumentStore(MagicMock(), blobs).delete_pdf(tenant_id=uuid4(), storage_key=key)
    assert blobs.get(key=key) == b"%PDF-x"


def test_put_registers_rollback_cleanup() -> None:
    """Flush failure deletes the object and drops the rollback key."""
    session = MagicMock()
    session.info = {}
    session.scalar.return_value = None
    session.flush.side_effect = RuntimeError("db down")
    blobs = InMemoryObjectBlobStore()
    documents = S3BackedReceiptDocumentStore(session, blobs)
    tenant_id = uuid4()
    pdf = b"%PDF-1.4 orphan-guard"
    with pytest.raises(RuntimeError, match="db down"):
        documents.put_pdf(tenant_id=tenant_id, content=pdf, metadata=_meta(user_id=uuid4(), pdf=pdf))
    assert blobs._objects == {}  # noqa: SLF001 — intentional store inspection
    assert session.info.get("_piggies_s3_rollback_keys") == set()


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
