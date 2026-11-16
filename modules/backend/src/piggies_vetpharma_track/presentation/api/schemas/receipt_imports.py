"""Receipt-import HTTP schemas. The client never sends tenant_id or a storage key."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from piggies_vetpharma_track.domain.receipt_intelligence.pdf_document import (
    MAX_RECEIPT_FILENAME_LENGTH,
    MAX_RECEIPT_PDF_BYTES,
)

_MAX_BASE64_CHARS = (MAX_RECEIPT_PDF_BYTES * 4) // 3 + 16


class CreateReceiptImportRequestBody(BaseModel):
    """Supplier, site, and barn chosen before the PDF is uploaded."""

    supplier_id: UUID
    destination_site_id: UUID
    destination_barn_id: UUID


class AttachReceiptDocumentRequestBody(BaseModel):
    """One PDF, base64, matching the existing attachment JSON boundary."""

    filename: str = Field(min_length=1, max_length=1024)
    content_base64: str = Field(min_length=1, max_length=_MAX_BASE64_CHARS)


class ReceiptDocumentResponse(BaseModel):
    """Evidence metadata. Bytes and storage keys stay off this payload."""

    bundle_id: UUID
    sha256: str
    mime_type: str
    byte_size: int
    page_count: int
    original_filename: str = Field(max_length=MAX_RECEIPT_FILENAME_LENGTH)


class ReceiptDocumentContentResponse(BaseModel):
    """Original PDF for an authorized reviewer. Not a storage URL."""

    bundle_id: UUID
    mime_type: str
    original_filename: str = Field(max_length=MAX_RECEIPT_FILENAME_LENGTH)
    content_base64: str


class TextTokenResponse(BaseModel):
    """One positioned text run on a page."""

    text: str
    x: float
    y: float


class PageArtifactResponse(BaseModel):
    """Page text and the tokens it was built from."""

    page_number: int
    input_method: str
    extracted_text: str
    tokens: list[TextTokenResponse]


class InvoiceSegmentResponse(BaseModel):
    """Proposed invoice span. Ambiguous spans are not a second import."""

    invoice_number: str | None
    start_page: int
    end_page: int
    status: str


class TableSegmentResponse(BaseModel):
    """Detected table region."""

    start_page: int
    end_page: int
    header_signature: str
    continuation: bool


class LineFragmentResponse(BaseModel):
    """One physical line of evidence."""

    page_number: int
    line_index: int
    raw_text: str
    continuation: bool


class TotalComponentResponse(BaseModel):
    """Labeled total kept as text."""

    page_number: int
    label: str
    scope: str
    amount_text: str


class ExtractionSummaryResponse(BaseModel):
    """Latest extraction, including reviewable page and line evidence."""

    status: str
    input_method: str | None
    blocking_codes: list[str]
    submission_blocked: bool
    invoice_numbers: list[str]
    page_artifact_count: int
    pages: list[PageArtifactResponse] = Field(default_factory=list)
    invoices: list[InvoiceSegmentResponse] = Field(default_factory=list)
    tables: list[TableSegmentResponse] = Field(default_factory=list)
    lines: list[LineFragmentResponse] = Field(default_factory=list)
    totals: list[TotalComponentResponse] = Field(default_factory=list)


class ReceiptImportResponse(BaseModel):
    """Import draft, optional PDF metadata, and the latest extraction."""

    id: UUID
    supplier_id: UUID
    destination_site_id: UUID
    destination_barn_id: UUID
    state: str
    created_by_user_id: UUID
    uploaded_at: datetime
    document: ReceiptDocumentResponse | None
    extraction: ExtractionSummaryResponse | None
    receipt_date: date | None = None
    approved_at: datetime | None = None
    cancelled_at: datetime | None = None


class ReceiptDraftLineResponse(BaseModel):
    """One parsed receipt row and whether it was copied onto the draft order."""

    description: str
    quantity: Decimal
    unit_cost: Decimal | None
    matched_item_id: UUID | None
    included: bool
    reason: str


class ReceiptDraftOrderResponse(BaseModel):
    """Draft purchase order opened from a receipt, plus the parse report."""

    purchase_order_id: UUID | None
    po_number: str | None
    created: bool
    lines: list[ReceiptDraftLineResponse]


class ReceiptTotalResponse(BaseModel):
    """One total printed on the receipt, as text."""

    label: str
    amount_text: str


class PurchaseOrderReceiptReviewResponse(BaseModel):
    """Parsed rows and printed totals behind a receipt-backed purchase order."""

    receipt_import_id: UUID | None
    lines: list[ReceiptDraftLineResponse]
    totals: list[ReceiptTotalResponse]


class ChangeReceiptSupplierRequestBody(BaseModel):
    """Supplier that should own this receipt and its unconfirmed order."""

    supplier_id: UUID


class ProvisionReceiptCatalogRequestBody(BaseModel):
    """Optional scope: one parsed row, optionally linked to an existing product."""

    line_index: int | None = Field(default=None, ge=0)
    reference_product_id: UUID | None = None
    item_name: str | None = Field(default=None, max_length=255)


class ProvisionReceiptCatalogResponse(BaseModel):
    """Supplier catalog rows created or reused from parsed receipt lines."""

    products_created: int
    items_created: int
    products_reused: int
    items_reused: int
    lines_registered: int


class ReceiptImportListResponse(BaseModel):
    """Stored receipt imports, newest first. Extraction is loaded on the detail route."""

    items: list[ReceiptImportResponse]


class ReceiptAiAssistLineResponse(BaseModel):
    """Advisory classification & candidate match for one extracted receipt line."""

    line_index: int
    page_number: int
    raw_text: str
    kind: str
    kind_confidence: Decimal
    suggested_item_id: UUID | None = None
    suggested_item_name: str | None = None
    match_confidence: Decimal
    requires_medical_compliance_review: bool
    medical_compliance_score: Decimal


class ReceiptAiAssistResponse(BaseModel):
    """``POST /v1/procurement/receipt-imports/{receipt_import_id}/ai-assist``."""

    receipt_import_id: UUID
    source: str
    degraded: bool
    degraded_reason: str | None = None
    lines_evaluated: int
    lines: list[ReceiptAiAssistLineResponse]
    latency_ms: int
