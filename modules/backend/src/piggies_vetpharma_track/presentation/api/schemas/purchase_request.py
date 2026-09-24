"""HTTP schemas for purchase requests."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class PurchaseRequestLineBody(BaseModel):
    """class PurchaseRequestLineBody."""

    item_id: UUID
    qty_requested: Decimal = Field(gt=0)
    qty_uom: str = Field(min_length=1, max_length=32)
    line_number: int = Field(default=1, ge=1)


class CreatePurchaseRequestBody(BaseModel):
    """class CreatePurchaseRequestBody."""

    destination_site_id: UUID
    lines: list[PurchaseRequestLineBody] = Field(min_length=1)
    note: str | None = Field(default=None, max_length=512)


class DecidePurchaseRequestBody(BaseModel):
    """class DecidePurchaseRequestBody."""

    expected_version: int = Field(ge=1)
    decided_at: datetime | None = None


class CancelPurchaseRequestBody(BaseModel):
    """class CancelPurchaseRequestBody."""

    expected_version: int = Field(ge=1)
    cancelled_at: datetime | None = None


class ConvertLinePricingBody(BaseModel):
    """class ConvertLinePricingBody."""

    item_id: UUID
    line_number: int = Field(ge=1)
    unit_cost: Decimal = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)


class ConvertPurchaseRequestBody(BaseModel):
    """class ConvertPurchaseRequestBody."""

    expected_version: int = Field(ge=1)
    supplier_id: UUID
    po_number: str = Field(min_length=1, max_length=64)
    converted_at: datetime | None = None
    line_pricing: list[ConvertLinePricingBody] = Field(min_length=1)
    supplier_invoice_ref: str | None = Field(default=None, max_length=128)


class PurchaseRequestLineResponse(BaseModel):
    """class PurchaseRequestLineResponse."""

    line_id: UUID
    line_number: int
    item_id: UUID
    qty_requested: Decimal
    qty_uom: str


class PurchaseRequestResponse(BaseModel):
    """class PurchaseRequestResponse."""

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


class PurchaseRequestListResponse(BaseModel):
    """class PurchaseRequestListResponse."""

    items: list[PurchaseRequestResponse]
    next_cursor: str | None = None
    limit: int
