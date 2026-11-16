"""Unit tests for batched legacy bytea → object-store migration."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from piggies_vetpharma_track.infrastructure.persistence.migrate_receipt_blobs import (
    migrate_legacy_bytea,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
    InMemoryObjectBlobStore,
)


def _row(*, tenant_id, content: bytes, storage_key: str | None = None):
    bundle_id = uuid4()
    key = storage_key or f"ri/{tenant_id}/{bundle_id}"
    return SimpleNamespace(
        id=bundle_id,
        tenant_id=tenant_id,
        storage_key=key,
        sha256=hashlib.sha256(content).hexdigest(),
        mime_type="application/pdf",
        content=content,
    )


def test_migrate_batches_and_commits() -> None:
    tenant_id = uuid4()
    payloads = [f"%PDF-{i}".encode() for i in range(3)]
    rows = [_row(tenant_id=tenant_id, content=payload) for payload in payloads]
    session = MagicMock()
    # First call returns 2 rows, second returns 1, third empty.
    session.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=rows[:2])),
        MagicMock(all=MagicMock(return_value=rows[2:])),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    blobs = InMemoryObjectBlobStore()
    migrated, skipped = migrate_legacy_bytea(session, blobs, dry_run=False, batch_size=2)
    assert migrated == 3
    assert skipped == 0
    assert session.commit.call_count == 2
    for row, payload in zip(rows, payloads, strict=True):
        assert blobs.get(key=row.storage_key) == payload
        assert row.content is None


def test_migrate_skips_bad_key_and_sha() -> None:
    tenant_id = uuid4()
    good = _row(tenant_id=tenant_id, content=b"%PDF-good")
    bad_key = _row(tenant_id=tenant_id, content=b"%PDF-key", storage_key="other/x")
    bad_sha = _row(tenant_id=tenant_id, content=b"%PDF-sha")
    bad_sha.sha256 = "0" * 64
    session = MagicMock()
    session.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=[good, bad_key, bad_sha])),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    blobs = InMemoryObjectBlobStore()
    migrated, skipped = migrate_legacy_bytea(session, blobs, dry_run=False, batch_size=10)
    assert migrated == 1
    assert skipped == 2
    assert blobs.get(key=good.storage_key) == b"%PDF-good"
