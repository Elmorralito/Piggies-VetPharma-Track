"""HTTP schemas for purchase-order receiving (FR-3.2)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode128


class ReceivePurchaseOrderLineRequestBody(BaseModel):
    """Receive quantity of a confirmed PO line into a bin as a new lot."""

    model_config = ConfigDict(extra="forbid")

    purchase_order_line_id: UUID
    bin_id: UUID
    quantity: Decimal = Field(gt=0)
    qty_uom: str = Field(min_length=1, max_length=32)
    unit_cost: Decimal = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)
    lot_code: OptionalCode128 = ""
    received_at: datetime | None = None
    expiry_date: date | None = None


class ReceivePurchaseOrderLineResponse(BaseModel):
    """Identifiers created by one atomic receive."""

    model_config = ConfigDict(extra="forbid")

    inventory_lot_id: UUID
    purchase_order_line_receipt_id: UUID
    input_transaction_id: UUID
