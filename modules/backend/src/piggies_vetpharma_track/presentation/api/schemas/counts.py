"""HTTP schemas for physical inventory counts (FR-6.x)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OpenInventoryCountRequestBody(BaseModel):
    """POST /api/v1/counts body."""

    model_config = ConfigDict(extra="forbid")

    bin_id: UUID
    opened_at: datetime | None = None


class CompleteCountLineRequestBody(BaseModel):
    """One counted line on POST /counts/complete."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    counted_qty: Decimal = Field(ge=0)
    quantity_uom: str = Field(min_length=1)


class CompleteInventoryCountRequestBody(BaseModel):
    """POST /api/v1/counts/complete — open, lines, close, auto-adjust in one call."""

    model_config = ConfigDict(extra="forbid")

    bin_id: UUID
    lines: list[CompleteCountLineRequestBody] = Field(default_factory=list)
    # Legacy single-line fields (merged into ``lines`` when ``lines`` is empty).
    item_id: UUID | None = None
    counted_qty: Decimal | None = Field(default=None, ge=0)
    quantity_uom: str | None = Field(default=None, min_length=1)
    occurred_at: datetime | None = None
    reason_code: str = Field(default="PHYSICAL_COUNT", min_length=1)
    approved_by_user_id: UUID | None = None

    @model_validator(mode="after")
    def require_at_least_one_line(self) -> CompleteInventoryCountRequestBody:
        """Accept lines[] or a single item_id + counted_qty + quantity_uom shorthand."""
        if self.lines:
            return self
        if self.item_id is not None and self.counted_qty is not None and self.quantity_uom:
            self.lines = [
                CompleteCountLineRequestBody(
                    item_id=self.item_id,
                    counted_qty=self.counted_qty,
                    quantity_uom=self.quantity_uom,
                )
            ]
            return self
        raise ValueError("Provide lines, or item_id + counted_qty + quantity_uom")


class CountApproverCandidateResponse(BaseModel):
    """User eligible to approve a count adjustment."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    email: str
    display_name: str


class CountApproverListResponse(BaseModel):
    """Approver candidates for a bin's count adjustment."""

    model_config = ConfigDict(extra="forbid")

    items: list[CountApproverCandidateResponse]


class UpsertInventoryCountLineRequestBody(BaseModel):
    """PUT /api/v1/counts/{id}/lines body."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    counted_qty: Decimal = Field(ge=0)
    quantity_uom: str = Field(min_length=1)


class CloseInventoryCountRequestBody(BaseModel):
    """POST /api/v1/counts/{id}/close body."""

    model_config = ConfigDict(extra="forbid")

    closed_at: datetime | None = None


class AdjustInventoryCountLineRequestBody(BaseModel):
    """POST /api/v1/counts/{id}/lines/{line_id}/adjust body."""

    model_config = ConfigDict(extra="forbid")

    reason_code: str = Field(min_length=1)
    approved_by_user_id: UUID
    occurred_at: datetime | None = None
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


class CompleteInventoryCountResponse(BaseModel):
    """Result of POST /counts/complete."""

    model_config = ConfigDict(extra="forbid")

    count: InventoryCountResponse
    adjusted: bool
    adjustment_transaction_id: UUID | None = None
    within_tolerance: bool = False
    needs_approver: bool = False


class UnadjustedVarianceExceptionResponse(BaseModel):
    """Closed line awaiting variance adjustment."""

    model_config = ConfigDict(extra="forbid")

    count_id: UUID
    line_id: UUID
    bin_id: UUID
    item_id: UUID
    counted_qty: Decimal
    expected_qty: Decimal
    variance: Decimal
    quantity_uom: str
    closed_at: datetime


class UnadjustedVarianceExceptionListResponse(BaseModel):
    """Closed-count variances that were never adjusted."""

    model_config = ConfigDict(extra="forbid")

    items: list[UnadjustedVarianceExceptionResponse]
    limit: int = Field(ge=1, le=200)


class BinDueForCountResponse(BaseModel):
    """Bin whose last closed count is older than the stale threshold."""

    model_config = ConfigDict(extra="forbid")

    bin_id: UUID
    last_closed_at: datetime
    days_since_last_count: int = Field(ge=0)


class BinDueForCountListResponse(BaseModel):
    """Bins due for a count given the stale-days threshold."""

    model_config = ConfigDict(extra="forbid")

    items: list[BinDueForCountResponse]
    stale_days: int = Field(ge=1, le=365)
    limit: int = Field(ge=1, le=200)


class InventoryCountListResponse(BaseModel):
    """Cursor-paginated page of inventory counts."""

    model_config = ConfigDict(extra="forbid")

    items: list[InventoryCountResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
