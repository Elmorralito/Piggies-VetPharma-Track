"""Allow null receipt_document_bundle.content after object-store offload.

Revision ID: 0092_receipt_doc_content_nullable
Revises: 0091_unused_catalog_delete
Create Date: 2026-11-16 18:00:00.000000

When DOCUMENT_STORE_BACKEND=s3, new uploads store PDF bytes in S3 and leave
content NULL. Legacy rows keep bytea until the migrate-to-object-store job
copies them and nulls the column (see docs/receipt-intelligence-strategy.md).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0092_receipt_doc_content_nullable"
down_revision: str | None = "0091_unused_catalog_delete"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "receipt_document_bundle",
        "content",
        existing_type=sa.LargeBinary(),
        nullable=True,
    )


def downgrade() -> None:
    # Destructive: S3-only rows become empty bytea and are not restored from the bucket.
    op.execute(sa.text("UPDATE receipt_document_bundle SET content = decode('', 'hex') WHERE content IS NULL"))
    op.alter_column(
        "receipt_document_bundle",
        "content",
        existing_type=sa.LargeBinary(),
        nullable=False,
    )
