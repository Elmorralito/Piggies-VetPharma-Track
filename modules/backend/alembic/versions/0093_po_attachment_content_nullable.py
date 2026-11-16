"""Allow null purchase_order_attachment.content after object-store offload.

Revision ID: 0093_po_attach_content_null
Revises: 0092_receipt_doc_content_null
Create Date: 2026-11-16 20:30:00.000000

When DOCUMENT_STORE_BACKEND=s3, new PO attachment uploads store bytes in S3
and leave content NULL. Legacy rows keep bytea until migrate_po_attachment_blobs
copies them and nulls the column (see docs/receipt-intelligence-strategy.md).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0093_po_attach_content_null"
down_revision: str | None = "0092_receipt_doc_content_null"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "purchase_order_attachment",
        "content",
        existing_type=sa.LargeBinary(),
        nullable=True,
    )


def downgrade() -> None:
    # Destructive: S3-only rows become empty bytea and are not restored from the bucket.
    op.execute(sa.text("UPDATE purchase_order_attachment SET content = decode('', 'hex') WHERE content IS NULL"))
    op.alter_column(
        "purchase_order_attachment",
        "content",
        existing_type=sa.LargeBinary(),
        nullable=False,
    )
