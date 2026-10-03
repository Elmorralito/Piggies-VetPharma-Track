"""Receipt extraction artifacts (REQ-RI-3 / increment 2).

Revision ID: 0048_receipt_extraction_assembly
Revises: 0047_receipt_import_foundation
Create Date: 2026-10-02 21:20:00.000000

Page, segment, line, and total rows are evidence for review. They do not create
purchase orders, lots, or ledger rows. A page break is not an invoice boundary.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0048_receipt_extraction_assembly"
down_revision: str | None = "0047_receipt_import_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_TABLES: tuple[str, ...] = (
    "receipt_page_artifact",
    "receipt_invoice_segment",
    "receipt_table_segment",
    "receipt_import_line_fragment",
    "receipt_total_component",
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


def _run_fk(name: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id", "extraction_run_id"],
        ["receipt_extraction_run.tenant_id", "receipt_extraction_run.id"],
        name=name,
    )


def upgrade() -> None:
    op.add_column(
        "receipt_extraction_run",
        sa.Column("blocking_codes", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )
    op.add_column(
        "receipt_extraction_run",
        sa.Column("invoice_numbers", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )
    op.add_column(
        "receipt_extraction_run",
        sa.Column("submission_blocked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint(
        "input_method_known",
        "receipt_extraction_run",
        "input_method IS NULL OR input_method IN ('embedded_text', 'ocr', 'ocr_required', 'mixed')",
    )
    op.create_index(
        "ix_receipt_extraction_run_tenant_id_status",
        "receipt_extraction_run",
        ["tenant_id", "status"],
    )
    op.create_table(
        "receipt_page_artifact",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("input_method", sa.String(length=32), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.CheckConstraint("page_number > 0", name="page_number_positive"),
        sa.CheckConstraint(
            "input_method IN ('embedded_text', 'ocr', 'ocr_required', 'mixed')",
            name="input_method_known",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _run_fk("fk_receipt_page_artifact_run"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint(
            "tenant_id",
            "extraction_run_id",
            "page_number",
            name="uq_receipt_page_artifact_run_page",
        ),
    )
    op.create_index(
        "ix_receipt_page_artifact_tenant_id_run_id",
        "receipt_page_artifact",
        ["tenant_id", "extraction_run_id"],
    )
    op.create_table(
        "receipt_invoice_segment",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_number", sa.String(length=64), nullable=True),
        sa.Column("start_page", sa.Integer(), nullable=False),
        sa.Column("end_page", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.CheckConstraint("start_page > 0 AND end_page >= start_page", name="page_span"),
        sa.CheckConstraint("status IN ('proposed', 'ambiguous')", name="status_known"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _run_fk("fk_receipt_invoice_segment_run"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_receipt_invoice_segment_tenant_id_run_id",
        "receipt_invoice_segment",
        ["tenant_id", "extraction_run_id"],
    )
    op.create_table(
        "receipt_table_segment",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("start_page", sa.Integer(), nullable=False),
        sa.Column("end_page", sa.Integer(), nullable=False),
        sa.Column("header_signature", sa.String(length=255), nullable=False),
        sa.Column("continuation", sa.Boolean(), nullable=False),
        sa.CheckConstraint("start_page > 0 AND end_page >= start_page", name="page_span"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _run_fk("fk_receipt_table_segment_run"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_receipt_table_segment_tenant_id_run_id",
        "receipt_table_segment",
        ["tenant_id", "extraction_run_id"],
    )
    op.create_table(
        "receipt_import_line_fragment",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("line_index", sa.Integer(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("continuation", sa.Boolean(), nullable=False),
        sa.CheckConstraint("page_number > 0 AND line_index >= 0", name="line_position"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _run_fk("fk_receipt_import_line_fragment_run"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_receipt_import_line_fragment_tenant_id_run_id",
        "receipt_import_line_fragment",
        ["tenant_id", "extraction_run_id"],
    )
    op.create_table(
        "receipt_total_component",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("amount_text", sa.String(length=64), nullable=False),
        sa.CheckConstraint("page_number > 0", name="page_number_positive"),
        sa.CheckConstraint(
            "scope IN ('final_payable', 'page_subtotal', 'merchandise_subtotal', 'adjustment')",
            name="scope_known",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _run_fk("fk_receipt_total_component_run"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_receipt_total_component_tenant_id_run_id",
        "receipt_total_component",
        ["tenant_id", "extraction_run_id"],
    )
    for table in _NEW_TABLES:
        _enable_rls(table)


def downgrade() -> None:
    for table in reversed(_NEW_TABLES):
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"')
        op.drop_index(f"ix_{table}_tenant_id_run_id", table_name=table)
        op.drop_table(table)
    op.drop_index("ix_receipt_extraction_run_tenant_id_status", table_name="receipt_extraction_run")
    op.drop_constraint("input_method_known", "receipt_extraction_run", type_="check")
    op.drop_column("receipt_extraction_run", "submission_blocked")
    op.drop_column("receipt_extraction_run", "invoice_numbers")
    op.drop_column("receipt_extraction_run", "blocking_codes")
