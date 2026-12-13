"""HTTP schemas for suppliers and purchase-order writes (FR-3.1 / FR-3.3)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64
from piggies_vetpharma_track.presentation.api.schemas.receipt_imports import PendingProductProposalResponse


class ReceiptTotalFormulaPayload(BaseModel):
    """Per-supplier sign coefficients for receipt total calculation."""

    model_config = ConfigDict(extra="forbid")

    discount_sign: int = Field(default=-1, ge=-1, le=1)
    retention_sign: int = Field(default=-1, ge=-1, le=1)
    iva_sign: int = Field(default=1, ge=-1, le=1)


class SupplierContactBody(BaseModel):
    """One optional supplier contact. Every field may be omitted."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    webpage: str | None = Field(default=None, max_length=512)
    is_primary: bool = False


class CreateSupplierRequestBody(BaseModel):
    """POST /api/v1/procurement/suppliers body."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    identification_number: str | None = Field(default=None, max_length=64)
    identifier_type_id: UUID | None = None
    industry: str | None = Field(default=None, max_length=128)
    contacts: list[SupplierContactBody] = Field(default_factory=list, max_length=20)
    receipt_total_formula: ReceiptTotalFormulaPayload = Field(default_factory=ReceiptTotalFormulaPayload)


class SupplierContactResponse(BaseModel):
    """Stored supplier contact channels."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    phone: str | None = None
    email: str | None = None
    webpage: str | None = None
    is_primary: bool = False


class SupplierResponse(BaseModel):
    """Supplier record."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    is_active: bool
    identification_number: str | None = None
    identifier_type_id: UUID | None = None
    identifier_type_code: str | None = None
    identifier_type_name: str | None = None
    identifier_type_name_es: str | None = None
    industry: str | None = None
    contacts: list[SupplierContactResponse] = Field(default_factory=list)
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    receipt_total_formula: ReceiptTotalFormulaPayload = Field(default_factory=ReceiptTotalFormulaPayload)


class SupplierIdentifierTypeOption(BaseModel):
    """Identification type offered on the supplier profile screen."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    name_es: str | None = None
    data_type: str
    is_active: bool


class SupplierListResponse(BaseModel):
    """Cursor-paginated page of suppliers."""

    model_config = ConfigDict(extra="forbid")

    items: list[SupplierResponse]
    industries: list[str] = Field(default_factory=list)
    identifier_types: list[SupplierIdentifierTypeOption] = Field(default_factory=list)
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)


class CreatePurchaseOrderLineBody(BaseModel):
    """One line on POST /procurement/purchase-orders."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    line_number: int = Field(ge=1)
    qty_ordered: Decimal = Field(gt=0)
    qty_uom: str = Field(min_length=1, max_length=32)
    unit_cost: Decimal = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)


class CreatePurchaseOrderRequestBody(BaseModel):
    """POST /api/v1/procurement/purchase-orders body."""

    model_config = ConfigDict(extra="forbid")

    supplier_id: UUID
    destination_site_id: UUID
    po_number: OptionalCode64 = ""
    lines: list[CreatePurchaseOrderLineBody] = Field(min_length=1)
    supplier_invoice_ref: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def require_distinct_line_numbers(self) -> CreatePurchaseOrderRequestBody:
        """Reject duplicate line numbers on the same PO."""
        numbers = [line.line_number for line in self.lines]
        if len(numbers) != len(set(numbers)):
            raise ValueError("line_number must be unique per purchase order")
        return self


class ConfirmPurchaseOrderRequestBody(BaseModel):
    """POST /api/v1/procurement/purchase-orders/{id}/confirm body."""

    model_config = ConfigDict(extra="forbid")

    confirmed_at: datetime | None = None


class CancelPurchaseOrderLineRequestBody(BaseModel):
    """POST /api/v1/procurement/purchase-orders/{id}/lines/{line_id}/cancel body."""

    model_config = ConfigDict(extra="forbid")

    cancelled_at: datetime | None = None


class UpdateSupplierRequestBody(BaseModel):
    """PATCH /api/v1/procurement/suppliers/{id} body."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    identification_number: str | None = Field(default=None, max_length=64)
    identifier_type_id: UUID | None = None
    industry: str | None = Field(default=None, max_length=128)
    contacts: list[SupplierContactBody] | None = Field(default=None, max_length=20)
    receipt_total_formula: ReceiptTotalFormulaPayload | None = None


class UpdatePurchaseOrderRequestBody(BaseModel):
    """PATCH draft purchase order (unconfirmed only)."""

    model_config = ConfigDict(extra="forbid")

    supplier_invoice_ref: str | None = Field(default=None, max_length=128)
    invoice_date: date | None = None
    destination_site_id: UUID | None = None


class CancelPurchaseOrderRequestBody(BaseModel):
    """POST /api/v1/procurement/purchase-orders/{id}/cancel body."""

    model_config = ConfigDict(extra="forbid")

    cancelled_at: datetime | None = None


class PurchaseOrderLineReceiptResponse(BaseModel):
    """Receive fact with optional ledger txn for corrections (FR-4.3)."""

    model_config = ConfigDict(extra="forbid")

    receipt_id: UUID
    quantity: Decimal
    qty_uom: str
    received_at: datetime
    input_transaction_id: UUID | None
    already_corrected: bool = False


class PurchaseOrderLineResponse(BaseModel):
    """One purchase order line with ordered quantity and unit cost."""

    model_config = ConfigDict(extra="forbid")

    line_id: UUID
    line_number: int
    item_id: UUID
    qty_ordered: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str
    qty_received: Decimal
    line_status: str
    cancelled_at: datetime | None
    receipts: list[PurchaseOrderLineReceiptResponse] = Field(default_factory=list)


class PurchaseOrderSummaryResponse(BaseModel):
    """Purchase order header; ``lines`` is set only when list is called with ``include_lines=true``."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    supplier_id: UUID
    destination_site_id: UUID
    po_number: str
    confirmed_at: datetime | None
    status: str
    supplier_invoice_ref: str | None = None
    cancelled_at: datetime | None = None
    purchase_request_id: UUID | None = None
    created_at: datetime | None = None
    invoice_date: date | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    receipt_total_formula: ReceiptTotalFormulaPayload = Field(default_factory=ReceiptTotalFormulaPayload)
    receipt_filename: str | None = None
    line_count: int = 0
    lines: list[PurchaseOrderLineResponse] | None = None


class PurchaseOrderDetailResponse(BaseModel):
    """Purchase order with its lines."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    supplier_id: UUID
    destination_site_id: UUID
    po_number: str
    confirmed_at: datetime | None
    status: str
    lines: list[PurchaseOrderLineResponse]
    supplier_invoice_ref: str | None = None
    cancelled_at: datetime | None = None
    purchase_request_id: UUID | None = None
    created_at: datetime | None = None
    invoice_date: date | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    receipt_total_formula: ReceiptTotalFormulaPayload = Field(default_factory=ReceiptTotalFormulaPayload)
    pending_products: list[PendingProductProposalResponse] = Field(default_factory=list)


class PurchaseOrderListResponse(BaseModel):
    """Cursor-paginated page of purchase order summaries."""

    model_config = ConfigDict(extra="forbid")

    items: list[PurchaseOrderSummaryResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
