"""HTTP schemas for purchase-order metadata and line corrections."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PurchaseOrderCorrectionSearchHitResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: UUID
    po_number: str
    status: str
    destination_site_id: UUID
    destination_site_label: str
    supplier_id: UUID
    supplier_label: str
    supplier_invoice_ref: str | None = None
    invoice_date: date | None = None
    receipt_backed: bool = False
    cancelled_at: datetime | None = None


class PurchaseOrderCorrectionSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str
    limit: int
    items: list[PurchaseOrderCorrectionSearchHitResponse] = Field(default_factory=list)


class CorrectPurchaseOrderMetadataRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: UUID
    reason: str = Field(min_length=3, max_length=4000)
    destination_site_id: UUID | None = None
    supplier_id: UUID | None = None
    invoice_date: date | None = None
    supplier_invoice_ref: str | None = Field(default=None, max_length=128)


class CorrectPurchaseOrderMetadataResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correction_id: UUID
    purchase_order_id: UUID
    fields_changed: list[str] = Field(default_factory=list)


class SoftDeletePurchaseOrderRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: UUID
    reason: str = Field(min_length=3, max_length=4000)


class RestorePurchaseOrderRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: UUID
    reason: str = Field(min_length=3, max_length=4000)


class PurchaseOrderLineCorrectionViewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_id: UUID
    line_number: int
    item_id: UUID
    item_code: str
    item_name: str
    qty_ordered: Decimal
    qty_received: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str
    cancelled_at: datetime | None = None
    can_edit_pricing: bool
    can_adjust_qty: bool
    can_cancel_line: bool
    can_substitute_item: bool


class PurchaseOrderLineCorrectionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: UUID
    items: list[PurchaseOrderLineCorrectionViewResponse] = Field(default_factory=list)


class CorrectPurchaseOrderLineRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_line_id: UUID
    reason: str = Field(min_length=3, max_length=4000)
    qty_ordered: Decimal | None = None
    unit_cost: Decimal | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    qty_uom: str | None = Field(default=None, max_length=32)
    item_id: UUID | None = None
    cancel_line: bool = False


class CorrectPurchaseOrderLineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correction_id: UUID
    purchase_order_line_id: UUID
    purchase_order_id: UUID
    fields_changed: list[str] = Field(default_factory=list)
