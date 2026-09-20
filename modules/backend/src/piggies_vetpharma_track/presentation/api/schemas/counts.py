"""HTTP schemas for physical inventory counts (FR-6.x)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OpenInventoryCountRequestBody(BaseModel):
    """POST /api/v1/counts body."""

    model_config = ConfigDict(extra="forbid")

    bin_id: UUID
    opened_at: datetime


class UpsertInventoryCountLineRequestBody(BaseModel):
    """PUT /api/v1/counts/{id}/lines body."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    counted_qty: Decimal = Field(ge=0)
    quantity_uom: str = Field(min_length=1)


class CloseInventoryCountRequestBody(BaseModel):
    """POST /api/v1/counts/{id}/close body."""

    model_config = ConfigDict(extra="forbid")

    closed_at: datetime


class AdjustInventoryCountLineRequestBody(BaseModel):
    """POST /api/v1/counts/{id}/lines/{line_id}/adjust body."""

    model_config = ConfigDict(extra="forbid")

    reason_code: str = Field(min_length=1)
    approved_by_user_id: UUID
    occurred_at: datetime
    corrects_transaction_id: UUID | None = None


class CountLineResponse(BaseModel):
    """One count line with derived variance when closed."""

    model_config = ConfigDict(extra="forbid")

    line_id: UUID
    item_id: UUID
    counted_qty: Decimal
    expected_qty: Decimal | None
    quantity_uom: str
    variance: Decimal | None
    adjustment_transaction_id: UUID | None


class InventoryCountResponse(BaseModel):
    """Count snapshot returned by open/upsert/close."""

    model_config = ConfigDict(extra="forbid")

    count_id: UUID
    bin_id: UUID
    status: str
    opened_at: datetime
    closed_at: datetime | None
    lines: list[CountLineResponse]


class AdjustInventoryCountLineResponse(BaseModel):
    """Adjustment result including the ledger transaction id."""

    model_config = ConfigDict(extra="forbid")

    count: InventoryCountResponse
    transaction_id: UUID
    variance: Decimal


class InventoryCountListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[InventoryCountResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
