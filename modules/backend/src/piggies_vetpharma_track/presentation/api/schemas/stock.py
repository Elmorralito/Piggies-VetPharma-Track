"""Stock query response schemas (FR-4.4)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class StockOnHandResponse(BaseModel):
    item_id: UUID
    bin_id: UUID
    quantity: Decimal
    quantity_uom: str | None = None
    as_of: datetime | None = None
    duration_ms: float
    p95_ms: float | None = Field(
        default=None,
        description="Process-local p95 for stock_on_hand samples when available",
    )


class BinContentLineResponse(BaseModel):
    item_id: UUID
    quantity: Decimal
    quantity_uom: str | None = None


class BinContentsResponse(BaseModel):
    bin_id: UUID
    lines: list[BinContentLineResponse]
    as_of: datetime | None = None
    duration_ms: float
    p95_ms: float | None = None
