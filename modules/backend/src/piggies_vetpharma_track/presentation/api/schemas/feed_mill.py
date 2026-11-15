"""HTTP schemas for feed rations and mill batches (FR-2.5 / FR-2.6)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode128


class CreateRationLineBody(BaseModel):
    """One ingredient line (percent inclusion) on POST /feed-mill/rations."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    pct_inclusion: Decimal = Field(gt=0)


class CreateRationRequestBody(BaseModel):
    """POST /api/v1/feed-mill/rations body."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    version: int = Field(ge=1)
    target_stage: str = Field(min_length=1, max_length=64)
    lines: list[CreateRationLineBody] = Field(min_length=1)


class RationLineResponse(BaseModel):
    """One ingredient line of a ration."""

    model_config = ConfigDict(extra="forbid")

    line_id: UUID
    item_id: UUID
    pct_inclusion: Decimal


class RationSummaryResponse(BaseModel):
    """Feed mill ration header with ingredient lines (list embeds lines to avoid N+1)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    version: int
    target_stage: str
    lines: list[RationLineResponse] = Field(default_factory=list)


class RationDetailResponse(BaseModel):
    """Feed mill ration with its ingredient lines."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    version: int
    target_stage: str
    lines: list[RationLineResponse]


class RationListResponse(BaseModel):
    """Cursor-paginated page of ration summaries."""

    model_config = ConfigDict(extra="forbid")

    items: list[RationSummaryResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)


class CreateFeedBatchRequestBody(BaseModel):
    """POST /api/v1/feed-mill/batches body."""

    model_config = ConfigDict(extra="forbid")

    ration_id: UUID
    lot_code: OptionalCode128 = ""
    quantity: Decimal = Field(gt=0)
    quantity_uom: str = Field(min_length=1, max_length=32)
    produced_at: datetime | None = None


class FeedBatchResponse(BaseModel):
    """Feed batch produced from a ration."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    ration_id: UUID
    lot_code: str
    quantity: Decimal
    quantity_uom: str
    produced_at: datetime


class FeedBatchListResponse(BaseModel):
    """Cursor-paginated page of feed batches."""

    model_config = ConfigDict(extra="forbid")

    items: list[FeedBatchResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
