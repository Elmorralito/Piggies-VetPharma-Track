"""Receipt evidence review columns.

Revision ID: 0049_receipt_evidence_review
Revises: 0048_receipt_extraction_assembly
Create Date: 2026-10-02 21:40:00.000000

Drops the one-import-per-bundle unique key so a later confirmed segment can
point at the same PDF. Adds positioned tokens on each page artifact.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0049_receipt_evidence_review"
down_revision: str | None = "0048_receipt_extraction_assembly"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_receipt_import_tenant_bundle", "receipt_import", type_="unique")
    op.create_index(
        "ix_receipt_import_tenant_id_bundle_id",
        "receipt_import",
        ["tenant_id", "source_bundle_id"],
    )
    op.add_column(
        "receipt_page_artifact",
        sa.Column("tokens", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("receipt_page_artifact", "tokens")
    op.drop_index("ix_receipt_import_tenant_id_bundle_id", table_name="receipt_import")
    op.create_unique_constraint(
        "uq_receipt_import_tenant_bundle",
        "receipt_import",
        ["tenant_id", "source_bundle_id"],
    )
