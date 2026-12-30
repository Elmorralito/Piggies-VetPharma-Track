"""Copy legacy ``receipt_document_bundle.content`` rows into object storage.

Cutover order (fail closed if skipped):

1. Apply Alembic ``0092_receipt_doc_content_null`` (content may be NULL).
2. Set ``DOCUMENT_STORE_BACKEND=s3`` + ``DOCUMENT_S3_*`` on backend and
   ``worker-receipt-extract`` (same ``backend.existingSecret``).
3. Deploy so new uploads skip ``bytea``.
4. Run this job from a context with HTTPS egress to S3 (backend exec or a Job
   with the same egress as backend — the Helm ``migrate`` Job is Alembic-only
   and has no public HTTPS when NetworkPolicy is on).
5. Verify extraction / download, then rely on S3 only.

    python -m piggies_vetpharma_track.infrastructure.persistence.migrate_receipt_blobs
    python -m piggies_vetpharma_track.infrastructure.persistence.migrate_receipt_blobs --batch-size 25

Verifies SHA-256 before nulling ``content``. Idempotent: rows with
``content IS NULL`` are skipped. Batched commits avoid loading the whole
corpus into one transaction. Rollback: S3 versioning / re-run; DB bytea is
cleared only after a matching digest.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import sys
from uuid import UUID

from sqlalchemy import and_, or_, select, text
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

_DEFAULT_BATCH = 50


def _expected_prefix(tenant_id: UUID) -> str:
    return f"ri/{tenant_id}/"


def _migrate_one_row(
    row: ReceiptDocumentBundle,
    blobs: S3ObjectBlobStore,
    *,
    dry_run: bool,
) -> str:
    """Return ``migrated`` or ``skipped`` for one legacy row."""
    assert row.content is not None
    if not row.storage_key.startswith(_expected_prefix(row.tenant_id)):
        logger.error(
            "skip bad storage_key bundle_id=%s storage_key=%s",
            row.id,
            row.storage_key,
        )
        return "skipped"
    body = bytes(row.content)
    digest = hashlib.sha256(body).hexdigest()
    if digest != row.sha256:
        logger.error(
            "skip sha256 mismatch bundle_id=%s storage_key=%s",
            row.id,
            row.storage_key,
        )
        return "skipped"
    if dry_run:
        logger.info(
            "dry-run would migrate storage_key=%s bytes=%s",
            row.storage_key,
            len(body),
        )
        return "migrated"
    blobs.put(
        key=row.storage_key,
        body=body,
        content_type=row.mime_type,
        sha256=row.sha256,
    )
    fetched = blobs.get(key=row.storage_key)
    if hashlib.sha256(fetched).hexdigest() != row.sha256:
        logger.error("post-put verify failed storage_key=%s", row.storage_key)
        return "skipped"
    row.content = None
    return "migrated"


def migrate_legacy_bytea(
    session: Session,
    blobs: S3ObjectBlobStore,
    *,
    dry_run: bool,
    batch_size: int = _DEFAULT_BATCH,
) -> tuple[int, int]:
    """Return (migrated, skipped) counts for rows still holding ``content``.

    Processes keyset-ordered batches and commits after each batch (unless dry-run).
    """
    if batch_size < 1:
        msg = "batch_size must be >= 1"
        raise ValueError(msg)

    migrated = 0
    skipped = 0
    after_tenant: UUID | None = None
    after_id: UUID | None = None

    while True:
        session.execute(text("SET LOCAL row_security = off"))
        query = (
            select(ReceiptDocumentBundle)
            .where(ReceiptDocumentBundle.content.is_not(None))
            .order_by(ReceiptDocumentBundle.tenant_id, ReceiptDocumentBundle.id)
            .limit(batch_size)
            .options(undefer(ReceiptDocumentBundle.content))
        )
        if after_tenant is not None and after_id is not None:
            query = query.where(
                or_(
                    ReceiptDocumentBundle.tenant_id > after_tenant,
                    and_(
                        ReceiptDocumentBundle.tenant_id == after_tenant,
                        ReceiptDocumentBundle.id > after_id,
                    ),
                )
            )
        rows = list(session.scalars(query).all())
        if not rows:
            break

        batch_migrated = 0
        for row in rows:
            outcome = _migrate_one_row(row, blobs, dry_run=dry_run)
            if outcome == "migrated":
                migrated += 1
                batch_migrated += 1
            else:
                skipped += 1

        after_tenant = rows[-1].tenant_id
        after_id = rows[-1].id
        if not dry_run:
            session.commit()
            logger.info(
                "batch committed size=%s migrated_in_batch=%s after=%s/%s",
                len(rows),
                batch_migrated,
                after_tenant,
                after_id,
            )
        else:
            session.rollback()

    return migrated, skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Count candidates without writing")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=_DEFAULT_BATCH,
        help=f"Rows per commit (default {_DEFAULT_BATCH})",
    )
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
        secret_access_key=settings.document_s3_secret_access_key.get_secret_value(),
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
        migrated, skipped = migrate_legacy_bytea(
            session,
            blobs,
            dry_run=args.dry_run,
            batch_size=args.batch_size,
        )
    finally:
        session.close()
        engine.dispose()
    logger.info("done migrated=%s skipped=%s dry_run=%s", migrated, skipped, args.dry_run)
    return 0 if skipped == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
