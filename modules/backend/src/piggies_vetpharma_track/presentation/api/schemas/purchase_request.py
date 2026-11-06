"""HTTP schemas for purchase requests."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class PurchaseRequestLineBody(BaseModel):
    """One requested product line on POST /purchase-requests."""

    reference_product_id: UUID
    qty_requested: Decimal = Field(gt=0)
    qty_uom: str | None = Field(default=None, min_length=1, max_length=32)
    line_number: int = Field(default=1, ge=1)


class CreatePurchaseRequestBody(BaseModel):
    """POST /api/v1/purchase-requests body — creates a draft PR."""

    destination_site_id: UUID
    lines: list[PurchaseRequestLineBody] = Field(min_length=1)
    note: str | None = Field(default=None, max_length=512)


class DecidePurchaseRequestBody(BaseModel):
    """Approve/reject body; expected_version guards against concurrent edits."""

    expected_version: int = Field(ge=1)
    decided_at: datetime | None = None


class CancelPurchaseRequestBody(BaseModel):
    """Cancel body; expected_version guards against concurrent edits."""

    expected_version: int = Field(ge=1)
    cancelled_at: datetime | None = None


class ConvertLinePricingBody(BaseModel):
    """Resolved supplier item + unit cost for one PR line when converting to a PO."""

    line_number: int = Field(ge=1)
    item_id: UUID
    unit_cost: Decimal = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)


class ConvertPurchaseRequestBody(BaseModel):
    """Convert an approved PR to a PO; expected_version guards concurrent edits."""

    expected_version: int = Field(ge=1)
    supplier_id: UUID
    po_number: OptionalCode64 = ""
    converted_at: datetime | None = None
    line_pricing: list[ConvertLinePricingBody] = Field(min_length=1)
    supplier_invoice_ref: str | None = Field(default=None, max_length=128)


class PurchaseRequestLineResponse(BaseModel):
    """One requested product line of a purchase request."""

    line_id: UUID
    line_number: int
    reference_product_id: UUID
    item_id: UUID | None = None
    qty_requested: Decimal
    qty_uom: str


class PurchaseRequestResponse(BaseModel):
    """Purchase request with status, version, decision, and lines."""

    id: UUID
    destination_site_id: UUID
    status: str
    version: int
    note: str | None
    requested_by_user_id: UUID
    decided_at: datetime | None
    decided_by_user_id: UUID | None
    cancelled_at: datetime | None
    cancelled_by_user_id: UUID | None
    converted_at: datetime | None
    converted_by_user_id: UUID | None
    purchase_order_id: UUID | None
    lines: list[PurchaseRequestLineResponse]
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None


class PurchaseRequestListResponse(BaseModel):
    """Cursor-paginated page of purchase requests."""

    items: list[PurchaseRequestResponse]
    next_cursor: str | None = None
    limit: int
