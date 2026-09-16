"""Stock query and consume response schemas (FR-4.4 / FR-8.x)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StockOnHandResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    next_cursor: str | None = None
    limit: int | None = None


class ConsumeInventoryRequestBody(BaseModel):
    """FEFO consume request; ``vfd_id`` is required for VFD-controlled items."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    bin_id: UUID
    quantity: Decimal = Field(gt=0)
    quantity_uom: str = Field(min_length=1)
    occurred_at: datetime
    vfd_id: UUID | None = None
    correlation_id: UUID | None = None


class ConsumeInventoryLegResponse(BaseModel):
    """One negative ledger row written for a consumed lot."""

    lot_id: UUID
    input_transaction_id: UUID
    quantity: Decimal


class DoseLimitApproachingResponse(BaseModel):
    """Dose-warning event emitted alongside a successful consumption (FR-8.4)."""

    alert_id: UUID
    vfd_id: UUID
    consumed_dose: Decimal
    dose_limit: Decimal
    threshold_ratio_bps: int
    correlation_id: UUID


class ConsumeInventoryResponse(BaseModel):
    """Consumption legs written, with the VFD used and any dose warning."""

    legs: list[ConsumeInventoryLegResponse]
    vfd_id: UUID | None = None
    dose_warning: DoseLimitApproachingResponse | None = None
