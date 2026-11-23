"""HTTP schemas for stock transfers (FR-5.x)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InitiateStockTransferRequestBody(BaseModel):
    """POST /api/v1/transfers body."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    lot_id: UUID
    source_bin_id: UUID
    destination_bin_id: UUID
    quantity: Decimal = Field(gt=0)
    quantity_uom: str = Field(min_length=1)
    initiated_at: datetime | None = None


class CompleteStockTransferRequestBody(BaseModel):
    """POST /api/v1/transfers/{id}/complete body."""

    model_config = ConfigDict(extra="forbid")

    completed_at: datetime | None = None


class CancelStockTransferRequestBody(BaseModel):
    """POST /api/v1/transfers/{id}/cancel body."""

    model_config = ConfigDict(extra="forbid")

    cancelled_at: datetime | None = None


class UpdateStockTransferRequestBody(BaseModel):
    """PATCH /api/v1/transfers/{id} body (initiated transfers only)."""

    model_config = ConfigDict(extra="forbid")

    destination_bin_id: UUID | None = None
    initiated_at: datetime | None = None


class StockTransferResponse(BaseModel):
    """Transfer snapshot returned by initiate/complete/cancel."""

    model_config = ConfigDict(extra="forbid")

    transfer_id: UUID
    status: str
    item_id: UUID
    lot_id: UUID
    source_bin_id: UUID
    destination_bin_id: UUID
    quantity: Decimal
    quantity_uom: str
    entered_quantity: Decimal | None = None
    entered_uom: str | None = None
    conversion_factor: Decimal | None = None
    destination_lot_id: UUID | None = None
    outbound_transaction_id: UUID | None
    inbound_transaction_id: UUID | None
    initiated_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None


class StockTransferListResponse(BaseModel):
    """Cursor-paginated page of stock transfers."""

    model_config = ConfigDict(extra="forbid")

    items: list[StockTransferResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
