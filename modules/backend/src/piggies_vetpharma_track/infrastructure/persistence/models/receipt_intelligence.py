"""Receipt-import evidence tables. Workflow rows, not inventory facts."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, deferred, mapped_column

from piggies_vetpharma_track.domain.receipt_intelligence.import_state import IMPORT_STATES
from piggies_vetpharma_track.domain.receipt_intelligence.pdf_document import (
    MAX_RECEIPT_PDF_BYTES,
    MAX_RECEIPT_PDF_PAGES,
)
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

_STATE_LIST = ", ".join(f"'{state}'" for state in sorted(IMPORT_STATES))


class ReceiptDocumentBundle(Base):
    """Immutable original PDF metadata for one tenant.

    Payload bytes live in object storage when ``DOCUMENT_STORE_BACKEND=s3``;
    ``content`` remains for the SQL backend and for dual-read during migration.
    """

    __tablename__ = "receipt_document_bundle"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "uploaded_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_document_bundle_uploaded_by",
        ),
        UniqueConstraint("tenant_id", "sha256", name="uq_receipt_document_bundle_tenant_sha256"),
        UniqueConstraint("tenant_id", "storage_key", name="uq_receipt_document_bundle_tenant_storage_key"),
        CheckConstraint("char_length(trim(storage_key)) > 0", name="storage_key_nonempty"),
        CheckConstraint("char_length(trim(original_filename)) > 0", name="filename_nonempty"),
        CheckConstraint("mime_type = 'application/pdf'", name="mime_pdf"),
        CheckConstraint("char_length(sha256) = 64", name="sha256_hex"),
        CheckConstraint(
            f"byte_size > 0 AND byte_size <= {MAX_RECEIPT_PDF_BYTES}",
            name="byte_size_range",
        ),
        CheckConstraint(
            f"page_count > 0 AND page_count <= {MAX_RECEIPT_PDF_PAGES}",
            name="page_count_range",
        ),
        Index("ix_receipt_document_bundle_tenant_id_uploaded_at", "tenant_id", "uploaded_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[bytes | None] = deferred(mapped_column(LargeBinary, nullable=True))
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )


class ReceiptImport(TimestampMixin, Base):
    """Reviewed intake draft. Finalization columns arrive in a later revision."""

    __tablename__ = "receipt_import"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
            name="fk_receipt_import_supplier",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_receipt_import_site",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_barn_id"],
            ["barn.tenant_id", "barn.id"],
            name="fk_receipt_import_barn",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_receipt_import_bin",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_bundle_id"],
            ["receipt_document_bundle.tenant_id", "receipt_document_bundle.id"],
            name="fk_receipt_import_bundle",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_import_created_by",
        ),
        CheckConstraint(f"state IN ({_STATE_LIST})", name="state_known"),
        CheckConstraint("intake_context IN ('general', 'feed_mill')", name="intake_context_known"),
        Index("ix_receipt_import_tenant_id_bundle_id", "tenant_id", "source_bundle_id"),
        Index("ix_receipt_import_tenant_id_site_id", "tenant_id", "destination_site_id"),
        Index("ix_receipt_import_tenant_id_supplier_id", "tenant_id", "supplier_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_barn_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_bin_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    intake_context: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'general'"))
    source_bundle_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_names: Mapped[dict[str, str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class ReceiptExtractionRun(TimestampMixin, Base):
    """One text or OCR attempt. Success stores evidence and stops at review."""

    __tablename__ = "receipt_extraction_run"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "receipt_import_id"],
            ["receipt_import.tenant_id", "receipt_import.id"],
            name="fk_receipt_extraction_run_import",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed')",
            name="status_known",
        ),
        CheckConstraint(
            "input_method IS NULL OR input_method IN ('embedded_text', 'ocr', 'ocr_required', 'mixed')",
            name="input_method_known",
        ),
        Index("ix_receipt_extraction_run_tenant_id_import_id", "tenant_id", "receipt_import_id"),
        Index("ix_receipt_extraction_run_tenant_id_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    receipt_import_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    engine_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    blocking_codes: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    invoice_numbers: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    submission_blocked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    ai_assist: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class ReceiptPageArtifact(Base):
    """Text evidence for one page. The HTTP summary does not return this text."""

    __tablename__ = "receipt_page_artifact"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["receipt_extraction_run.tenant_id", "receipt_extraction_run.id"],
            name="fk_receipt_page_artifact_run",
        ),
        UniqueConstraint(
            "tenant_id",
            "extraction_run_id",
            "page_number",
            name="uq_receipt_page_artifact_run_page",
        ),
        CheckConstraint("page_number > 0", name="page_number_positive"),
        CheckConstraint(
            "input_method IN ('embedded_text', 'ocr', 'ocr_required', 'mixed')",
            name="input_method_known",
        ),
        Index("ix_receipt_page_artifact_tenant_id_run_id", "tenant_id", "extraction_run_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    extraction_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    input_method: Mapped[str] = mapped_column(String(32), nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    tokens: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )


class ReceiptInvoiceSegment(Base):
    """Proposed invoice span. Ambiguous spans are not child imports."""

    __tablename__ = "receipt_invoice_segment"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["receipt_extraction_run.tenant_id", "receipt_extraction_run.id"],
            name="fk_receipt_invoice_segment_run",
        ),
        CheckConstraint("start_page > 0 AND end_page >= start_page", name="page_span"),
        CheckConstraint("status IN ('proposed', 'ambiguous')", name="status_known"),
        Index("ix_receipt_invoice_segment_tenant_id_run_id", "tenant_id", "extraction_run_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    extraction_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    invoice_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    start_page: Mapped[int] = mapped_column(Integer, nullable=False)
    end_page: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)


class ReceiptTableSegment(Base):
    """Table region. A repeated header without a new invoice is a continuation."""

    __tablename__ = "receipt_table_segment"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["receipt_extraction_run.tenant_id", "receipt_extraction_run.id"],
            name="fk_receipt_table_segment_run",
        ),
        CheckConstraint("start_page > 0 AND end_page >= start_page", name="page_span"),
        Index("ix_receipt_table_segment_tenant_id_run_id", "tenant_id", "extraction_run_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    extraction_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    start_page: Mapped[int] = mapped_column(Integer, nullable=False)
    end_page: Mapped[int] = mapped_column(Integer, nullable=False)
    header_signature: Mapped[str] = mapped_column(String(255), nullable=False)
    continuation: Mapped[bool] = mapped_column(Boolean, nullable=False)


class ReceiptImportLineFragment(Base):
    """One physical line. A page break does not close the previous line."""

    __tablename__ = "receipt_import_line_fragment"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["receipt_extraction_run.tenant_id", "receipt_extraction_run.id"],
            name="fk_receipt_import_line_fragment_run",
        ),
        CheckConstraint("page_number > 0 AND line_index >= 0", name="line_position"),
        Index("ix_receipt_import_line_fragment_tenant_id_run_id", "tenant_id", "extraction_run_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    extraction_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    line_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    continuation: Mapped[bool] = mapped_column(Boolean, nullable=False)


class ReceiptTotalComponent(Base):
    """Labeled total kept as text. Reconciliation is a later increment."""

    __tablename__ = "receipt_total_component"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["receipt_extraction_run.tenant_id", "receipt_extraction_run.id"],
            name="fk_receipt_total_component_run",
        ),
        CheckConstraint("page_number > 0", name="page_number_positive"),
        CheckConstraint(
            "scope IN ('final_payable', 'page_subtotal', 'merchandise_subtotal', 'adjustment')",
            name="scope_known",
        ),
        Index("ix_receipt_total_component_tenant_id_run_id", "tenant_id", "extraction_run_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    extraction_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_text: Mapped[str] = mapped_column(String(64), nullable=False)


class ReceiptAiAssistFeedback(TimestampMixin, Base):
    """Store-and-review thumbs vote on one AI-assist line (never mutates stock)."""

    __tablename__ = "receipt_ai_assist_feedback"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "receipt_import_id"],
            ["receipt_import.tenant_id", "receipt_import.id"],
            name="fk_receipt_ai_assist_feedback_import",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_ai_assist_feedback_user",
        ),
        UniqueConstraint(
            "tenant_id",
            "receipt_import_id",
            "line_index",
            "created_by_user_id",
            name="uq_receipt_ai_assist_feedback_user_line",
        ),
        CheckConstraint("vote IN ('up', 'down')", name="vote_known"),
        CheckConstraint(
            "reason IS NULL OR reason IN ("
            "'should_be_noise', 'should_be_merchandise', 'wrong_catalog', 'other', 'catalog_linked'"
            ")",
            name="reason_known",
        ),
        CheckConstraint("line_index >= 0", name="line_index_nonneg"),
        CheckConstraint("page_number >= 1", name="page_number_positive"),
        CheckConstraint("char_length(trim(raw_text)) > 0", name="raw_text_nonempty"),
        Index("ix_receipt_ai_assist_feedback_tenant_import", "tenant_id", "receipt_import_id"),
        Index("ix_receipt_ai_assist_feedback_tenant_vote", "tenant_id", "vote"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    receipt_import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    source_receipt_import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    line_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    kind_shown: Mapped[str] = mapped_column(String(64), nullable=False)
    vote: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chosen_catalog_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    assist_source: Mapped[str] = mapped_column(String(64), nullable=False)
    parser_miss: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class ReceiptPendingProduct(TimestampMixin, Base):
    """Staged new-product proposal from receipt intake; materialized on PO approval."""

    __tablename__ = "receipt_pending_product"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "receipt_import_id"],
            ["receipt_import.tenant_id", "receipt_import.id"],
            name="fk_receipt_pending_product_import",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_pending_product_user",
        ),
        CheckConstraint("line_index >= 0", name="ck_receipt_pending_product_line_index_nonneg"),
        CheckConstraint("char_length(trim(name)) > 0", name="ck_receipt_pending_product_name_nonempty"),
        CheckConstraint(
            "item_class IN ('supply', 'feed_ingredient', 'supervised_supply', 'medical_product')",
            name="ck_receipt_pending_product_item_class",
        ),
        CheckConstraint("qty_ordered > 0", name="ck_receipt_pending_product_qty_positive"),
        CheckConstraint("unit_cost >= 0", name="ck_receipt_pending_product_cost_nonneg"),
        CheckConstraint("withdrawal_days >= 0", name="ck_receipt_pending_product_withdrawal_nonneg"),
        CheckConstraint(
            "status IN ('pending', 'materialized', 'cancelled')",
            name="ck_receipt_pending_product_status",
        ),
        Index("ix_receipt_pending_product_tenant_import", "tenant_id", "receipt_import_id"),
        Index(
            "uq_receipt_pending_product_active_line",
            "tenant_id",
            "receipt_import_id",
            "line_index",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    receipt_import_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    item_class: Mapped[str] = mapped_column(String(32), nullable=False)
    base_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    sack_weight: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    bulk_density: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    requires_vfd: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    withdrawal_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    storage_condition: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'ambient'"),
    )
    active_ingredient: Mapped[str | None] = mapped_column(String(128), nullable=True)
    qty_ordered: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    qty_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default=text("'pending'"))
    materialized_product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    materialized_item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
