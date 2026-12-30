"""Select DocumentStore / PO attachment adapters from settings."""

from __future__ import annotations

from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.purchase_order_attachment import (
    PurchaseOrderAttachmentRepository,
)
from piggies_vetpharma_track.application.ports.receipt_intelligence import DocumentStore
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_attachment import (
    SqlAlchemyPurchaseOrderAttachmentRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_import import (
    SqlAlchemyReceiptDocumentStore,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
    S3BackedReceiptDocumentStore,
    S3ObjectBlobStore,
    build_s3_client,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_purchase_order_attachment import (
    S3BackedPurchaseOrderAttachmentRepository,
)

_BACKEND_SQL = "sql"
_BACKEND_S3 = "s3"


def _build_s3_blobs(settings: Settings) -> S3ObjectBlobStore:
    client = build_s3_client(
        region=settings.document_s3_region,
        endpoint_url=settings.document_s3_endpoint_url,
        access_key_id=settings.document_s3_access_key_id,
        secret_access_key=settings.document_s3_secret_access_key.get_secret_value(),
    )
    return S3ObjectBlobStore(
        bucket=settings.document_s3_bucket,
        client=client,
        compress=settings.document_s3_compress,
    )


def build_receipt_document_store(session: Session, settings: Settings) -> DocumentStore:
    """Return the SQL or S3-backed document store. Default remains SQL for tests/local."""
    backend = settings.document_store_backend.strip().lower()
    if backend in {_BACKEND_SQL, ""}:
        return SqlAlchemyReceiptDocumentStore(session)
    if backend != _BACKEND_S3:
        msg = f"Unsupported DOCUMENT_STORE_BACKEND={settings.document_store_backend!r}"
        raise ValueError(msg)
    return S3BackedReceiptDocumentStore(session, _build_s3_blobs(settings))


def build_purchase_order_attachment_repository(
    session: Session,
    settings: Settings,
) -> PurchaseOrderAttachmentRepository:
    """Return SQL or S3-backed PO attachment repository. Default remains SQL."""
    backend = settings.document_store_backend.strip().lower()
    if backend in {_BACKEND_SQL, ""}:
        return SqlAlchemyPurchaseOrderAttachmentRepository(session)
    if backend != _BACKEND_S3:
        msg = f"Unsupported DOCUMENT_STORE_BACKEND={settings.document_store_backend!r}"
        raise ValueError(msg)
    return S3BackedPurchaseOrderAttachmentRepository(session, _build_s3_blobs(settings))
