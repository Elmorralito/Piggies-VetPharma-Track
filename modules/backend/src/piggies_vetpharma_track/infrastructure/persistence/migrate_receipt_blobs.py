"""Copy legacy ``receipt_document_bundle.content`` rows into object storage.

Run after ``DOCUMENT_STORE_BACKEND=s3`` is configured and migration 0092 applied:

    python -m piggies_vetpharma_track.infrastructure.persistence.migrate_receipt_blobs

Verifies SHA-256 before nulling ``content``. Idempotent: rows with ``content IS NULL``
are skipped. Rollback: restore from S3 versioning / re-run is safe; DB bytea is
cleared only after a matching digest.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import sys

from sqlalchemy import select, text
from sqlalchemy.orm import Session, undefer

from piggies_vetpharma_track.infrastructure.config.settings import get_settings
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptDocumentBundle,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
    S3ObjectBlobStore,
    build_s3_client,
)
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)

logger = logging.getLogger(__name__)


def migrate_legacy_bytea(session: Session, blobs: S3ObjectBlobStore, *, dry_run: bool) -> tuple[int, int]:
    """Return (migrated, skipped) counts for rows still holding ``content``."""
    rows = session.scalars(
        select(ReceiptDocumentBundle)
        .where(ReceiptDocumentBundle.content.is_not(None))
        .options(undefer(ReceiptDocumentBundle.content))
    ).all()
    migrated = 0
    skipped = 0
    for row in rows:
        assert row.content is not None
        body = bytes(row.content)
        digest = hashlib.sha256(body).hexdigest()
        if digest != row.sha256:
            logger.error(
                "skip sha256 mismatch bundle_id=%s storage_key=%s",
                row.id,
                row.storage_key,
            )
            skipped += 1
            continue
        if dry_run:
            logger.info("dry-run would migrate storage_key=%s bytes=%s", row.storage_key, len(body))
            migrated += 1
            continue
        blobs.put(
            key=row.storage_key,
            body=body,
            content_type=row.mime_type,
            sha256=row.sha256,
        )
        fetched = blobs.get(key=row.storage_key)
        if hashlib.sha256(fetched).hexdigest() != row.sha256:
            logger.error("post-put verify failed storage_key=%s", row.storage_key)
            skipped += 1
            continue
        row.content = None
        migrated += 1
    if not dry_run:
        session.commit()
    return migrated, skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Count candidates without writing")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = get_settings()
    if settings.document_store_backend.strip().lower() != "s3":
        logger.error("DOCUMENT_STORE_BACKEND must be s3 for this migration")
        return 2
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
    engine = build_sync_engine(settings)
    factory = build_session_factory(engine)
    session = factory()
    try:
        # Operator job: table-owner / superuser path across tenants.
        session.execute(text("SET LOCAL row_security = off"))
        migrated, skipped = migrate_legacy_bytea(session, blobs, dry_run=args.dry_run)
    finally:
        session.close()
        engine.dispose()
    logger.info("done migrated=%s skipped=%s dry_run=%s", migrated, skipped, args.dry_run)
    return 0 if skipped == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
