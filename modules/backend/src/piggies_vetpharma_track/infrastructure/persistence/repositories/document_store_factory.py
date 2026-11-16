"""Select the ``DocumentStore`` adapter from settings."""

from __future__ import annotations

from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.receipt_intelligence import DocumentStore
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_import import (
    SqlAlchemyReceiptDocumentStore,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
    S3BackedReceiptDocumentStore,
    S3ObjectBlobStore,
    build_s3_client,
)

_BACKEND_SQL = "sql"
_BACKEND_S3 = "s3"


def build_receipt_document_store(session: Session, settings: Settings) -> DocumentStore:
    """Return the SQL or S3-backed document store. Default remains SQL for tests/local."""
    backend = settings.document_store_backend.strip().lower()
    if backend in {_BACKEND_SQL, ""}:
        return SqlAlchemyReceiptDocumentStore(session)
    if backend != _BACKEND_S3:
        msg = f"Unsupported DOCUMENT_STORE_BACKEND={settings.document_store_backend!r}"
        raise ValueError(msg)
    client = build_s3_client(
        region=settings.document_s3_region,
        endpoint_url=settings.document_s3_endpoint_url,
        access_key_id=settings.document_s3_access_key_id,
        secret_access_key=settings.document_s3_secret_access_key,
    )
    blobs = S3ObjectBlobStore(
        bucket=settings.document_s3_bucket,
        client=client,
        compress=settings.document_s3_compress,
    )
    return S3BackedReceiptDocumentStore(session, blobs)
