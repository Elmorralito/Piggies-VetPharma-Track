"""Application ports for receipt-import evidence. No catalog or ledger writes."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PendingProductProposalWrite:  # pylint: disable=too-many-instance-attributes
    """Payload to stage or update a pending new catalog product on one receipt line."""

    line_index: int
    raw_text: str
    name: str
    item_class: str
    base_uom: str
    qty_ordered: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str
    created_by_user_id: UUID
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    requires_vfd: bool = False
    withdrawal_days: int = 0
    storage_condition: str = "ambient"
    active_ingredient: str | None = None


@dataclass(frozen=True, slots=True)
class PendingProductProposalSnapshot:  # pylint: disable=too-many-instance-attributes
    """Persisted staged new-product proposal waiting for PO approval."""

    id: UUID
    receipt_import_id: UUID
    line_index: int
    raw_text: str
    name: str
    item_class: str
    base_uom: str
    sack_weight: Decimal | None
    bulk_density: Decimal | None
    requires_vfd: bool
    withdrawal_days: int
    storage_condition: str
    active_ingredient: str | None
    qty_ordered: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str
    status: str
    materialized_product_id: UUID | None
    materialized_item_id: UUID | None
    created_by_user_id: UUID
    created_at: datetime


@dataclass(frozen=True, slots=True)
class DocumentMetadata:
    """Server-derived facts about one uploaded PDF."""

    original_filename: str
    mime_type: str
    byte_size: int
    page_count: int
    sha256: str
    uploaded_by_user_id: UUID


@dataclass(frozen=True, slots=True)
class StoredDocument:
    """Locator for a tenant-partitioned PDF. The key is never client-supplied."""

    bundle_id: UUID
    storage_key: str
    sha256: str
    mime_type: str
    byte_size: int
    page_count: int
    original_filename: str


@dataclass(frozen=True, slots=True)
class ExtractionSummary:  # pylint: disable=too-many-instance-attributes
    """Latest extraction attempt, including the evidence a reviewer can read."""

    run_id: UUID
    status: str
    input_method: str | None
    blocking_codes: tuple[str, ...]
    submission_blocked: bool
    invoice_numbers: tuple[str, ...]
    page_artifact_count: int
    pages: tuple[PageArtifactWrite, ...] = ()
    invoices: tuple[InvoiceSegmentWrite, ...] = ()
    tables: tuple[TableSegmentWrite, ...] = ()
    lines: tuple[LineFragmentWrite, ...] = ()
    totals: tuple[TotalComponentWrite, ...] = ()
    ai_assist: Mapping[str, object] | None = None


@dataclass(frozen=True, slots=True)
class PageArtifactWrite:
    """One page of evidence written by the extractor."""

    page_number: int
    input_method: str
    extracted_text: str
    tokens: tuple[tuple[str, float, float], ...] = ()


@dataclass(frozen=True, slots=True)
class InvoiceSegmentWrite:
    """Proposed or ambiguous invoice span. Not a child import."""

    invoice_number: str | None
    start_page: int
    end_page: int
    status: str


@dataclass(frozen=True, slots=True)
class TableSegmentWrite:
    """Table region, including a repeated header that continues a prior page."""

    start_page: int
    end_page: int
    header_signature: str
    continuation: bool


@dataclass(frozen=True, slots=True)
class LineFragmentWrite:
    """One physical line. Continuation means the page break did not close it."""

    page_number: int
    line_index: int
    raw_text: str
    continuation: bool


@dataclass(frozen=True, slots=True)
class TotalComponentWrite:
    """Labeled total kept as text."""

    page_number: int
    label: str
    scope: str
    amount_text: str


@dataclass(frozen=True, slots=True)
class CompletedExtraction:  # pylint: disable=too-many-instance-attributes
    """Assembly evidence for one succeeded run. No catalog or ledger rows."""

    engine_version: str
    input_method: str
    blocking_codes: tuple[str, ...]
    submission_blocked: bool
    invoice_numbers: tuple[str, ...]
    pages: tuple[PageArtifactWrite, ...]
    invoices: tuple[InvoiceSegmentWrite, ...]
    tables: tuple[TableSegmentWrite, ...]
    lines: tuple[LineFragmentWrite, ...]
    totals: tuple[TotalComponentWrite, ...]
    ai_assist: Mapping[str, object] | None = None


@dataclass(frozen=True, slots=True)
class LeasedExtractionRun:
    """A pending run locked for this worker. The PDF key is server-generated."""

    run_id: UUID
    receipt_import_id: UUID
    storage_key: str


@dataclass(frozen=True, slots=True)
class LeaseResult:
    """One lease attempt. ``abandoned`` means a pending run had no PDF and was failed."""

    run: LeasedExtractionRun | None = None
    abandoned: bool = False


@dataclass(frozen=True, slots=True)
class SupplierCatalogCandidateRow:  # pylint: disable=too-many-instance-attributes
    """Active supplier catalog item with optional feed attributes for receipt matching."""

    item_id: UUID
    name: str
    base_uom: str
    reference_product_id: UUID
    item_class: str = "supply"
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    supplier_sku: str | None = None
    iva_percent: Decimal | None = None


@dataclass(frozen=True, slots=True)
class OrgReferenceProductCandidateRow:
    """Active org reference product for receipt AI matching when no supplier SKU exists yet."""

    reference_product_id: UUID
    name: str
    base_uom: str
    item_class: str = "supply"


@dataclass(frozen=True, slots=True)
class EligibleReceiptBin:  # pylint: disable=too-many-instance-attributes
    """Active destination bin under a site/barn allowed by effective feed storage mode."""

    bin_id: UUID
    bin_code: str
    bin_name: str
    pen_id: UUID
    barn_id: UUID
    barn_name: str
    storage_kind: str
    effective_feed_storage_mode: str
    capacity_quantity: Decimal | None = None
    capacity_uom: str | None = None


@dataclass(frozen=True, slots=True)
class ReceiptImportSnapshot:  # pylint: disable=too-many-instance-attributes
    """Read model for one import, its PDF metadata, and the latest extraction."""

    id: UUID
    supplier_id: UUID
    destination_site_id: UUID
    destination_barn_id: UUID
    state: str
    created_by_user_id: UUID
    uploaded_at: datetime
    document: StoredDocument | None
    extraction: ExtractionSummary | None = None
    line_names: Mapping[str, str] = field(default_factory=dict)
    receipt_date: date | None = None
    approved_at: datetime | None = None
    cancelled_at: datetime | None = None
    intake_context: str = "general"
    destination_bin_id: UUID | None = None


class DocumentStore(Protocol):
    """Persist and reopen original PDF bytes for one tenant."""

    def put_pdf(self, *, tenant_id: UUID, content: bytes, metadata: DocumentMetadata) -> StoredDocument:
        """Store ``content`` under a server-generated key."""

    def open(self, *, tenant_id: UUID, storage_key: str) -> bytes:
        """Return the original bytes for ``storage_key``."""

    def delete_pdf(self, *, tenant_id: UUID, storage_key: str) -> None:
        """Best-effort remove payload bytes for ``storage_key`` (no-op when bytes lived only in Postgres)."""


class ReceiptImportRepository(Protocol):  # pylint: disable=too-many-public-methods
    """Receipt-import workflow rows. Not a purchase order or a ledger."""

    def require_active_destination(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        destination_bin_id: UUID | None = None,
        intake_context: str = "general",
    ) -> None:
        """Reject a missing supplier or an invalid/disallowed barn or bin destination."""

    def add(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        created_by_user_id: UUID,
        intake_context: str = "general",
        destination_bin_id: UUID | None = None,
    ) -> ReceiptImportSnapshot:
        """Insert an ``uploaded`` import with no document."""

    def list_recent(self, *, tenant_id: UUID, limit: int) -> tuple[ReceiptImportSnapshot, ...]:
        """Newest imports for the tenant, without extraction payloads."""

    def get(self, *, tenant_id: UUID, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Load one import."""

    def get_for_update(self, *, tenant_id: UUID, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Load one import under a row lock."""

    def attach_bundle(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        document: StoredDocument,
    ) -> ReceiptImportSnapshot:
        """Point the import at a stored bundle. State stays ``uploaded`` until queued."""

    def queue_extraction(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        """Move ``uploaded``, ``needs_review``, or ``failed`` to ``extracting`` and insert a pending run."""

    def list_active_supplier_items(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
    ) -> tuple[tuple[UUID, str, str, UUID], ...]:
        """Active items for one supplier: id, name, base unit, reference_product_id."""

    def list_supplier_catalog_candidates(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
    ) -> tuple[SupplierCatalogCandidateRow, ...]:
        """Active supplier items enriched with item_class, sack_weight, and bulk_density."""

    def list_org_reference_product_candidates(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[OrgReferenceProductCandidateRow, ...]:
        """Active reference products for AI assist when a supplier SKU is not yet registered."""

    def list_eligible_bins(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        barn_id: UUID | None = None,
        intake_context: str = "general",
    ) -> tuple[EligibleReceiptBin, ...]:
        """List active bins under site/barn filtered by effective feed storage mode."""

    def cancel(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        cancelled_by_user_id: UUID | None = None,
    ) -> None:
        """Delete the import, its stored PDF, and its extraction rows when cancellation is legal.

        An unconfirmed order opened from the PDF is withdrawn with it. A confirmed or
        already cancelled order blocks removal. Records who cancelled it.
        """

    def set_supplier(self, *, tenant_id: UUID, receipt_import_id: UUID, supplier_id: UUID) -> ReceiptImportSnapshot:
        """Point a review or pending receipt, and its unconfirmed order, at another supplier.

        Lines already on that draft order are cancelled: they belong to the previous supplier.
        A confirmed order blocks the change.
        """

    def set_destination(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        destination_bin_id: UUID | None = None,
    ) -> ReceiptImportSnapshot:
        """Point a review or pending receipt, and its unconfirmed order, at another site/barn/bin."""

    def resolve_barn_for_site(
        self,
        *,
        tenant_id: UUID,
        destination_site_id: UUID,
        preferred_barn_id: UUID | None = None,
    ) -> UUID:
        """Prefer ``preferred_barn_id`` when it belongs to the site; otherwise the first active barn."""

    def set_line_name(self, *, tenant_id: UUID, receipt_import_id: UUID, key: str, name: str) -> None:
        """Keep the reviewed product name for the parsed row ``key`` (``page:line``)."""

    def set_manual_invoice_number(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        invoice_number: str,
    ) -> ReceiptImportSnapshot:
        """Store an operator-entered invoice number and clear ``INVOICE_NUMBER_MISSING``.

        No pattern validation — the value is kept as typed (trimmed) so a mis-parsed
        factura number can unblock draft PO open.
        """

    def update_ai_assist(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        ai_assist: Mapping[str, object],
    ) -> None:
        """Overwrite ``ai_assist`` on the latest extraction run (on-demand re-triage)."""

    def note_order_opened(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        """Move a reviewed import to ``pending_approval`` once its draft order exists."""

    def note_linked_order_confirmed(self, *, tenant_id: UUID, sha256: str) -> None:
        """Advance the import behind a confirmed receipt order to ``approved_for_apply``."""

    def note_linked_order_cancelled(self, *, tenant_id: UUID, sha256: str) -> None:
        """Keep the import and its PDF, marked cancelled by the approver."""

    def reopen_after_approver_cancel(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
    ) -> ReceiptImportSnapshot:
        """Revive the draft PO and re-queue PDF extraction from ``cancelled_by_approver``.

        Clears cancel (and confirmation) on the SHA-linked order when no line has
        received qty, then moves to ``extracting`` so the PDF is re-parsed before
        review. The stored PDF is kept.
        """

    def find_import_id_by_document_sha256(
        self,
        *,
        tenant_id: UUID,
        sha256: str,
    ) -> UUID | None:
        """Return the newest import whose stored PDF matches ``sha256``."""

    def upsert_pending_product(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        proposal: PendingProductProposalWrite,
    ) -> PendingProductProposalSnapshot:
        """Stage or update one pending new-product proposal for a receipt line."""

    def list_pending_products(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        status: str | None = "pending",
    ) -> tuple[PendingProductProposalSnapshot, ...]:
        """List staged new-product proposals for one receipt import."""

    def list_pending_products_by_document_sha256(
        self,
        *,
        tenant_id: UUID,
        sha256: str,
        status: str | None = "pending",
    ) -> tuple[PendingProductProposalSnapshot, ...]:
        """List staged new-product proposals for the receipt backing a SHA-256 PO."""

    def delete_pending_product(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        proposal_id: UUID,
    ) -> bool:
        """Remove one pending proposal while the PO is unconfirmed. Returns True if deleted."""

    def mark_pending_product_materialized(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        product_id: UUID,
        item_id: UUID,
    ) -> None:
        """Mark a pending proposal materialized after creating/reusing its catalog rows."""
