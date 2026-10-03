"""Receipt-import evidence schema (REQ-RI-1 / increment 1).

Revision ID: 0047_receipt_import_foundation
Revises: 0046_deleted_at
Create Date: 2026-10-02 20:10:00.000000

Tables hold intake drafts and the original PDF. They do not create purchase
orders, lots, or ledger rows. PDF bytes live in Postgres so tenant RLS covers
them, matching purchase_order_attachment. Extraction runs are a shell only.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047_receipt_import_foundation"
down_revision: str | None = "0046_deleted_at"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES: tuple[str, ...] = (
    "receipt_document_bundle",
    "receipt_import",
    "receipt_extraction_run",
)

_STATES = (
    "approved_for_apply",
    "cancelled",
    "extracting",
    "failed",
    "finalized",
    "needs_review",
    "pending_approval",
    "uploaded",
)


def _enable_rls(table: str) -> None:
    op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{table}"
        FOR ALL
        TO piggies_app
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def upgrade() -> None:
    op.create_table(
        "receipt_document_bundle",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("mime_type", sa.String(length=64), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("char_length(trim(storage_key)) > 0", name="storage_key_nonempty"),
        sa.CheckConstraint("char_length(trim(original_filename)) > 0", name="filename_nonempty"),
        sa.CheckConstraint("mime_type = 'application/pdf'", name="mime_pdf"),
        sa.CheckConstraint("char_length(sha256) = 64", name="sha256_hex"),
        sa.CheckConstraint("byte_size > 0 AND byte_size <= 10485760", name="byte_size_range"),
        sa.CheckConstraint("page_count > 0 AND page_count <= 40", name="page_count_range"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "uploaded_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_document_bundle_uploaded_by",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "sha256", name="uq_receipt_document_bundle_tenant_sha256"),
        sa.UniqueConstraint("tenant_id", "storage_key", name="uq_receipt_document_bundle_tenant_storage_key"),
    )
    op.create_index(
        "ix_receipt_document_bundle_tenant_id_uploaded_at",
        "receipt_document_bundle",
        ["tenant_id", "uploaded_at"],
    )
    state_sql = ", ".join(f"'{state}'" for state in _STATES)
    op.create_table(
        "receipt_import",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("destination_site_id", sa.Uuid(), nullable=False),
        sa.Column("destination_barn_id", sa.Uuid(), nullable=False),
        sa.Column("source_bundle_id", sa.Uuid(), nullable=True),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(f"state IN ({state_sql})", name="state_known"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
            name="fk_receipt_import_supplier",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "destination_site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_receipt_import_site",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "destination_barn_id"],
            ["barn.tenant_id", "barn.id"],
            name="fk_receipt_import_barn",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_bundle_id"],
            ["receipt_document_bundle.tenant_id", "receipt_document_bundle.id"],
            name="fk_receipt_import_bundle",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_import_created_by",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "source_bundle_id", name="uq_receipt_import_tenant_bundle"),
    )
    op.create_index(
        "ix_receipt_import_tenant_id_site_id",
        "receipt_import",
        ["tenant_id", "destination_site_id"],
    )
    op.create_index(
        "ix_receipt_import_tenant_id_supplier_id",
        "receipt_import",
        ["tenant_id", "supplier_id"],
    )
    op.create_table(
        "receipt_extraction_run",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("receipt_import_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("engine_version", sa.String(length=64), nullable=True),
        sa.Column("input_method", sa.String(length=32), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed')",
            name="status_known",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_import_id"],
            ["receipt_import.tenant_id", "receipt_import.id"],
            name="fk_receipt_extraction_run_import",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_receipt_extraction_run_tenant_id_import_id",
        "receipt_extraction_run",
        ["tenant_id", "receipt_import_id"],
    )
    for table in _TABLES:
        _enable_rls(table)


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"')
    op.drop_index("ix_receipt_extraction_run_tenant_id_import_id", table_name="receipt_extraction_run")
    op.drop_table("receipt_extraction_run")
    op.drop_index("ix_receipt_import_tenant_id_supplier_id", table_name="receipt_import")
    op.drop_index("ix_receipt_import_tenant_id_site_id", table_name="receipt_import")
    op.drop_table("receipt_import")
    op.drop_index(
        "ix_receipt_document_bundle_tenant_id_uploaded_at",
        table_name="receipt_document_bundle",
    )
    op.drop_table("receipt_document_bundle")
