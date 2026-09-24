"""HTTP schemas for suppliers and purchase-order writes (FR-3.1 / FR-3.3)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class CreateSupplierRequestBody(BaseModel):
    """POST /api/v1/procurement/suppliers body."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)


class SupplierResponse(BaseModel):
    """Supplier record."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    is_active: bool


class SupplierListResponse(BaseModel):
    """Cursor-paginated page of suppliers."""

    model_config = ConfigDict(extra="forbid")

    items: list[SupplierResponse]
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
    po_number: str = Field(min_length=1, max_length=64)
    lines: list[CreatePurchaseOrderLineBody] = Field(min_length=1)
    supplier_invoice_ref: str | None = Field(default=None, max_length=128)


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


class UpdatePurchaseOrderRequestBody(BaseModel):
    """PATCH draft purchase order (unconfirmed only)."""

    model_config = ConfigDict(extra="forbid")

    supplier_invoice_ref: str | None = Field(default=None, max_length=128)


class CancelPurchaseOrderRequestBody(BaseModel):
    """POST /api/v1/procurement/purchase-orders/{id}/cancel body."""

    model_config = ConfigDict(extra="forbid")

    cancelled_at: datetime | None = None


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


class PurchaseOrderSummaryResponse(BaseModel):
    """Purchase order header without lines."""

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


class PurchaseOrderListResponse(BaseModel):
    """Cursor-paginated page of purchase order summaries."""

    model_config = ConfigDict(extra="forbid")

    items: list[PurchaseOrderSummaryResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
