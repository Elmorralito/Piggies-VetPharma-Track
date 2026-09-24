"""Stock query and consume response schemas (FR-4.4 / FR-8.x)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StockOnHandResponse(BaseModel):
    """On-hand quantity for one item in one bin."""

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
    """On-hand quantity for one item in a bin."""

    item_id: UUID
    quantity: Decimal
    quantity_uom: str | None = None


class BinContentsResponse(BaseModel):
    """Items on hand in a bin, optionally cursor-paginated."""

    bin_id: UUID
    lines: list[BinContentLineResponse]
    as_of: datetime | None = None
    duration_ms: float
    p95_ms: float | None = None
    next_cursor: str | None = None
    limit: int | None = None


class ConsumptionResponse(BaseModel):
    """Ledger-derived consumption rollup over a day window."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    bin_id: UUID
    days: int
    quantity: Decimal
    quantity_uom: str | None = None
    average_daily_demand: Decimal
    duration_ms: float
    p95_ms: float | None = None


class ConsumeInventoryLineBody(BaseModel):
    """One product line in a bulk FEFO consume."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    quantity: Decimal = Field(gt=0)
    quantity_uom: str = Field(min_length=1)
    vfd_id: UUID | None = None
    correlation_id: UUID | None = None


class ConsumeInventoryRequestBody(BaseModel):
    """FEFO consume request.

    Accepts either a legacy single-item body or ``lines`` for bulk (all-or-nothing).
    ``vfd_id`` is required per VFD-controlled item (enforced in domain).
    """

    model_config = ConfigDict(extra="forbid")

    bin_id: UUID
    occurred_at: datetime | None = None
    lines: list[ConsumeInventoryLineBody] | None = Field(default=None, min_length=1)
    # Legacy single-item fields (normalized into ``lines`` when present).
    item_id: UUID | None = None
    quantity: Decimal | None = Field(default=None, gt=0)
    quantity_uom: str | None = Field(default=None, min_length=1)
    vfd_id: UUID | None = None
    correlation_id: UUID | None = None

    @model_validator(mode="after")
    def normalize_lines(self) -> ConsumeInventoryRequestBody:
        """Accept lines[] or a single item_id + quantity + quantity_uom shorthand."""
        if self.lines:
            return self
        if self.item_id is None or self.quantity is None or not self.quantity_uom:
            msg = "Provide lines[], or item_id + quantity + quantity_uom"
            raise ValueError(msg)
        self.lines = [
            ConsumeInventoryLineBody(
                item_id=self.item_id,
                quantity=self.quantity,
                quantity_uom=self.quantity_uom,
                vfd_id=self.vfd_id,
                correlation_id=self.correlation_id,
            ),
        ]
        return self

    def resolved_lines(self) -> list[ConsumeInventoryLineBody]:
        """Return the normalized consume lines."""
        if not self.lines:
            msg = "consume request has no lines"
            raise ValueError(msg)
        return self.lines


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


class ConsumeInventoryLineResultResponse(BaseModel):
    """Per-line outcome for bulk FEFO consume."""

    item_id: UUID
    legs: list[ConsumeInventoryLegResponse]
    vfd_id: UUID | None = None
    dose_warning: DoseLimitApproachingResponse | None = None


class ConsumeInventoryResponse(BaseModel):
    """Consumption legs written, with per-line results and legacy top-level fields."""

    legs: list[ConsumeInventoryLegResponse]
    line_results: list[ConsumeInventoryLineResultResponse] = Field(default_factory=list)
    vfd_id: UUID | None = None
    dose_warning: DoseLimitApproachingResponse | None = None
