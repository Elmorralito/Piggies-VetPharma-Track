"""Receipt-import HTTP schemas. The client never sends tenant_id or a storage key."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from piggies_vetpharma_track.domain.receipt_intelligence.pdf_document import (
    MAX_RECEIPT_FILENAME_LENGTH,
    MAX_RECEIPT_PDF_BYTES,
)

_MAX_BASE64_CHARS = (MAX_RECEIPT_PDF_BYTES * 4) // 3 + 16


class CreateReceiptImportRequestBody(BaseModel):
    """Supplier, site, barn, and optional intake context / destination bin chosen before PDF upload."""

    supplier_id: UUID
    destination_site_id: UUID
    destination_barn_id: UUID
    intake_context: Literal["general", "feed_mill"] = "general"
    destination_bin_id: UUID | None = None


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


class ReceiptAiCatalogNearMatchResponse(BaseModel):
    """Fuzzy neighbor from supplier SKU or org reference product (advisory)."""

    name: str
    score: Decimal
    item_id: UUID | None = None
    reference_product_id: UUID | None = None


class ReceiptAiAssistLineResponse(BaseModel):
    """Advisory classification & candidate match for one extracted receipt line."""

    line_index: int
    page_number: int
    raw_text: str
    kind: str
    kind_confidence: Decimal
    suggested_item_id: UUID | None = None
    suggested_item_name: str | None = None
    suggested_reference_product_id: UUID | None = None
    match_confidence: Decimal
    requires_medical_compliance_review: bool
    medical_compliance_score: Decimal
    parser_miss: bool = False
    pending_new_product: bool = False
    suggested_item_class: str | None = None
    suggested_uom: str | None = None
    suggested_sack_weight: Decimal | None = None
    near_matches: list[ReceiptAiCatalogNearMatchResponse] = Field(default_factory=list)


class ReceiptAiAssistResponse(BaseModel):
    """Kev/rules line triage produced during extraction (also re-runnable via ai-assist)."""

    receipt_import_id: UUID
    source: str
    degraded: bool
    degraded_reason: str | None = None
    lines_evaluated: int
    lines: list[ReceiptAiAssistLineResponse]
    latency_ms: int


class ReceiptAiAssistFeedbackRequestBody(BaseModel):
    """Thumbs vote or human catalog link on one AI-assist line (store-and-review; never finalizes).

    Votes and Similar/Link picks are re-read on the next ``POST …/ai-assist`` and injected into
    Kev System One state / kind / catalog_match instructions as advisory hints — they never
    update model weights (DEC-RI-6).
    """

    line_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    raw_text: str = Field(min_length=1, max_length=2000)
    kind_shown: str = Field(min_length=1, max_length=64)
    vote: Literal["up", "down"]
    assist_source: str = Field(min_length=1, max_length=64)
    parser_miss: bool = Field(
        default=False,
        description=(
            "True when the OCR/extraction surface looks wrong for this line "
            "(e.g. merchandise labeled noise, or noise labeled merchandise)."
        ),
    )
    reason: (
        Literal[
            "should_be_noise",
            "should_be_merchandise",
            "wrong_catalog",
            "other",
            "catalog_linked",
        ]
        | None
    ) = None
    chosen_catalog_name: str | None = Field(
        default=None,
        max_length=256,
        description="Supplier catalog product name when reason=catalog_linked (Similar/Link pick).",
    )


class ReceiptAiAssistFeedbackResponse(BaseModel):
    """One stored feedback row for review."""

    id: UUID
    receipt_import_id: UUID | None
    source_receipt_import_id: UUID | None
    line_index: int
    page_number: int
    raw_text: str
    kind_shown: str
    vote: str
    reason: str | None = None
    chosen_catalog_name: str | None = None
    assist_source: str
    parser_miss: bool
    created_by_user_id: UUID
    created_at: datetime
    updated_at: datetime


class ReceiptAiAssistFeedbackListResponse(BaseModel):
    """Votes stored against one receipt import."""

    items: list[ReceiptAiAssistFeedbackResponse]


class ReceiptAiAssistDetachedFeedbackListResponse(BaseModel):
    """Detached votes after import delete (cursor-paginated)."""

    items: list[ReceiptAiAssistFeedbackResponse]
    next_cursor: str | None = None


class UpdateDetachedReceiptAiAssistFeedbackBody(BaseModel):
    """Correct vote/reason on a detached AI-assist feedback row (store-and-review)."""

    vote: Literal["up", "down"]
    reason: (
        Literal[
            "should_be_noise",
            "should_be_merchandise",
            "wrong_catalog",
            "other",
            "catalog_linked",
        ]
        | None
    ) = None
    parser_miss: bool | None = Field(
        default=None,
        description="When set, updates the parser/OCR miss flag; otherwise leave unchanged.",
    )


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
    ai_assist: ReceiptAiAssistResponse | None = None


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
    intake_context: str = "general"
    destination_bin_id: UUID | None = None


class ReceiptDraftLineResponse(BaseModel):
    """One parsed receipt row and whether it was copied onto the draft order."""

    description: str
    quantity: Decimal
    unit_cost: Decimal | None
    matched_item_id: UUID | None
    included: bool
    reason: str
    qty_uom: str | None = None
    suggested_item_class: str | None = None
    suggested_sack_weight: Decimal | None = None
    total_weight_kg: Decimal | None = None
    price_note: str | None = None
    production_stage: str | None = None
    discount_percent: Decimal = Decimal("0")
    iva_percent: Decimal = Decimal("0")


# A delivery weighs well under this. The cap keeps a mistyped or hostile value out of the arithmetic.
MAX_DELIVERY_WEIGHT_KG = Decimal("1000000")


MAX_RECEIPT_MONEY = Decimal("100000000000")
MAX_RECEIPT_PERCENT = Decimal("100")


class ReceiptLineCorrectionInput(BaseModel):
    """Operator correction for one parsed receipt line."""

    model_config = ConfigDict(extra="forbid")

    line_index: int = Field(ge=0)
    quantity: Decimal | None = Field(default=None, gt=0, le=MAX_DELIVERY_WEIGHT_KG)
    unit_cost: Decimal | None = Field(default=None, ge=0, le=MAX_RECEIPT_MONEY)
    discount_percent: Decimal | None = Field(default=None, ge=0, le=MAX_RECEIPT_PERCENT)
    iva_percent: Decimal | None = Field(default=None, ge=0, le=MAX_RECEIPT_PERCENT)


class ReceiptManualLineInput(BaseModel):
    """Operator-added product line for merchandise omitted from PDF extraction or parsing."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID | None = None
    description: str = Field(default="", max_length=255)
    quantity: Decimal = Field(gt=0, le=MAX_DELIVERY_WEIGHT_KG)
    unit_cost: Decimal = Field(ge=0, le=MAX_RECEIPT_MONEY)
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=MAX_RECEIPT_PERCENT)
    iva_percent: Decimal = Field(default=Decimal("0"), ge=0, le=MAX_RECEIPT_PERCENT)

    @model_validator(mode="after")
    def _require_item_or_description(self) -> ReceiptManualLineInput:
        if self.item_id is None and not self.description.strip():
            raise ValueError("Either item_id or a non-empty description is required")
        return self


class ReceiptManualTotalsInput(BaseModel):
    """Operator-entered invoice totals when the PDF footer could not be read accurately."""

    model_config = ConfigDict(extra="forbid")

    merchandise_base: Decimal | None = Field(default=None, ge=0, le=MAX_RECEIPT_MONEY)
    iva: Decimal | None = Field(default=None, ge=0, le=MAX_RECEIPT_MONEY)
    payable: Decimal | None = Field(default=None, ge=0, le=MAX_RECEIPT_MONEY)
    subtractive: Decimal | None = Field(default=None, ge=0, le=MAX_RECEIPT_MONEY)


class ReceiptReconciliationSummaryResponse(BaseModel):
    """Numbers compared during reconciliation so the UI can show what was read and the exact gap."""

    lines_sum: Decimal
    printed_base: Decimal | None = None
    printed_iva: Decimal | None = None
    printed_payable: Decimal | None = None
    printed_additive: Decimal = Decimal("0")
    printed_subtractive: Decimal = Decimal("0")
    printed_units: int | None = None
    lines_units: Decimal = Decimal("0")
    printed_weight_kg: Decimal | None = None
    lines_weight_kg: Decimal | None = None
    money_delta: Decimal | None = None
    used_manual_totals: bool = False


class DraftReceiptPurchaseOrderRequestBody(BaseModel):
    """Optional overrides when previewing or opening a draft PO from a receipt."""

    invoice_date: date | None = None
    supplier_invoice_ref: str | None = Field(default=None, max_length=128)
    # Weight of the delivery as the user entered it (delivery note or scale), in kg.
    total_weight_kg: Decimal | None = Field(default=None, gt=0, le=MAX_DELIVERY_WEIGHT_KG)
    # Sack weight the user confirmed after a suggestion. Rows that show no unit then count in sacks.
    confirmed_sack_weight_kg: Decimal | None = Field(default=None, gt=0, le=1000)
    # Operator-entered invoice totals when the PDF footer was misread or incomplete.
    manual_totals: ReceiptManualTotalsInput | None = None
    # Operator quantity / unit-cost corrections for individual parsed lines.
    line_corrections: list[ReceiptLineCorrectionInput] = Field(default_factory=list)
    # Operator-added lines for products missing from PDF extraction or parsing.
    manual_lines: list[ReceiptManualLineInput] = Field(default_factory=list)


class SackSuggestionResponse(BaseModel):
    """Rows with no unit whose weight per unit is about one sack size. The user confirms or ignores it."""

    sack_weight_kg: Decimal
    units: Decimal
    weight_kg: Decimal


class PendingProductProposalResponse(BaseModel):
    """Staged new catalog product proposal waiting for PO approval."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    receipt_import_id: UUID
    line_index: int
    raw_text: str
    name: str
    item_class: Literal["supply", "feed_ingredient", "supervised_supply", "medical_product"]
    base_uom: str
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    requires_vfd: bool = False
    withdrawal_days: int = 0
    storage_condition: str = "ambient"
    active_ingredient: str | None = None
    qty_ordered: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str
    status: Literal["pending", "materialized", "cancelled"]
    materialized_product_id: UUID | None = None
    materialized_item_id: UUID | None = None
    created_at: datetime


class StageReceiptPendingProductRequestBody(BaseModel):
    """Stage or update a pending new catalog product on one unmatched receipt line."""

    model_config = ConfigDict(extra="forbid")

    line_index: int = Field(ge=0)
    name: str = Field(min_length=1, max_length=128)
    item_class: Literal["supply", "feed_ingredient", "supervised_supply", "medical_product"] = "supply"
    base_uom: str = Field(default="ea", min_length=1, max_length=32)
    sack_weight: Decimal | None = Field(default=None, gt=0)
    bulk_density: Decimal | None = Field(default=None, gt=0)
    requires_vfd: bool = False
    withdrawal_days: int = Field(default=0, ge=0)
    storage_condition: str = Field(default="ambient", min_length=1, max_length=32)
    active_ingredient: str | None = Field(default=None, max_length=128)
    raw_text: str | None = Field(default=None, max_length=512)
    confirmed_sack_weight_kg: Decimal | None = Field(default=None, gt=0)


class DeletedPendingProductResponse(BaseModel):
    """Result of removing a staged pending product proposal."""

    model_config = ConfigDict(extra="forbid")

    deleted: bool


class ReceiptDraftOrderResponse(BaseModel):
    """Draft purchase order opened from a receipt, plus the parse report."""

    purchase_order_id: UUID | None
    po_number: str | None
    created: bool
    lines: list[ReceiptDraftLineResponse]
    invoice_date: date | None = None
    # Totals checks that stopped the order from opening (feed receipts only).
    blocking_codes: list[str] = Field(default_factory=list)
    # Checks that did not stop the order but ask the user to review the receipt.
    review_codes: list[str] = Field(default_factory=list)
    total_weight_kg: Decimal | None = None
    estimated_iva: Decimal | None = None
    sack_suggestion: SackSuggestionResponse | None = None
    reconciliation: ReceiptReconciliationSummaryResponse | None = None
    pending_products: list[PendingProductProposalResponse] = Field(default_factory=list)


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


class ChangeReceiptDestinationRequestBody(BaseModel):
    """Site, barn, and optional bin that should own this receipt and its unconfirmed order."""

    destination_site_id: UUID
    destination_barn_id: UUID
    destination_bin_id: UUID | None = None


class ProvisionReceiptCatalogRequestBody(BaseModel):
    """Optional scope: one parsed row, optionally linked to an existing product or feed specs."""

    line_index: int | None = Field(default=None, ge=0)
    reference_product_id: UUID | None = None
    item_name: str | None = Field(default=None, max_length=255)
    item_class: Literal["supply", "feed_ingredient", "supervised_supply", "medical_product"] | None = None
    base_uom: str | None = Field(default=None, min_length=1, max_length=32)
    sack_weight: Decimal | None = Field(default=None, gt=0)
    bulk_density: Decimal | None = Field(default=None, gt=0)
    # Sack weight the user confirmed for rows that show no unit.
    confirmed_sack_weight_kg: Decimal | None = Field(default=None, gt=0, le=1000)


class EligibleReceiptBinResponse(BaseModel):
    """Active bin permitted under the destination barn/site feed storage mode."""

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


class EligibleReceiptBinListResponse(BaseModel):
    """Mode-filtered destination bins for a receipt import."""

    items: list[EligibleReceiptBinResponse]


class ProvisionReceiptCatalogResponse(BaseModel):
    """Supplier catalog rows created or reused from parsed receipt lines."""

    products_created: int
    items_created: int
    products_reused: int
    items_reused: int
    lines_registered: int
    registered_names: list[str] = Field(default_factory=list)
    created_product_names: list[str] = Field(default_factory=list)
    reused_product_names: list[str] = Field(default_factory=list)


class ReceiptImportListResponse(BaseModel):
    """Stored receipt imports, newest first. Extraction is loaded on the detail route."""

    items: list[ReceiptImportResponse]
