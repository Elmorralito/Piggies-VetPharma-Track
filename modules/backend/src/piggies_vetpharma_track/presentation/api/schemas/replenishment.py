"""HTTP schemas for stock policies and replenishment requests (FR-7.x)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UpsertStockPolicyRequestBody(BaseModel):
    """Create or replace stock-policy inputs for one item at one bin."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    bin_id: UUID
    average_daily_demand: Decimal = Field(ge=0)
    lead_time_days: Decimal = Field(ge=0)
    safety_stock: Decimal = Field(ge=0)
    quantity_uom: str = Field(min_length=1, max_length=32)
    is_active: bool = True


class StockPolicyResponse(BaseModel):
    """Policy inputs plus the derived reorder point (never stored)."""

    model_config = ConfigDict(extra="forbid")

    policy_id: UUID
    item_id: UUID
    bin_id: UUID
    average_daily_demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal
    quantity_uom: str
    is_active: bool
    reorder_point: Decimal


class DecideReplenishmentRequestBody(BaseModel):
    """Approve or reject body carrying the optimistic-lock version."""

    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    decided_at: datetime | None = None


class DispatchReplenishmentRequestBody(BaseModel):
    """Dispatch body with wall-clock time."""

    model_config = ConfigDict(extra="forbid")

    dispatched_at: datetime | None = None


class ReplenishmentRequestResponse(BaseModel):
    """Replenishment request snapshot returned after a write."""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    stock_policy_id: UUID
    item_id: UUID
    bin_id: UUID
    status: str
    version: int
    suggested_qty: Decimal
    quantity_uom: str
    decided_at: datetime | None
    decided_by_user_id: UUID | None
    dispatched_at: datetime | None
    dispatched_by_user_id: UUID | None


class EvaluateReorderPoliciesRequestBody(BaseModel):
    """Optional evaluation start time; defaults to now on the server."""

    model_config = ConfigDict(extra="forbid")

    started_at: datetime | None = None


class DraftRequestEventResponse(BaseModel):
    """One newly created draft from a reorder evaluation."""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    stock_policy_id: UUID
    item_id: UUID
    bin_id: UUID


class EvaluateReorderPoliciesResponse(BaseModel):
    """Outcome of a tenant reorder-policy evaluation job."""

    model_config = ConfigDict(extra="forbid")

    job_run_id: UUID
    status: str
    policies_evaluated: int
    drafts_skipped_duplicate: int
    drafts_created: list[DraftRequestEventResponse]


class ReplenishmentRequestListResponse(BaseModel):
    """Cursor-paginated page of replenishment requests."""

    model_config = ConfigDict(extra="forbid")

    items: list[ReplenishmentRequestResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)


class StockPolicyListResponse(BaseModel):
    """Stock policies (reorder min/max) matching the bin / item filter."""

    model_config = ConfigDict(extra="forbid")

    items: list[StockPolicyResponse]


class PrioritizeDraftsRequestBody(BaseModel):
    """Optional parameters for on-demand draft replenishment prioritization."""

    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=20, ge=1, le=20)


class PrioritizedDraftItemResponse(BaseModel):
    """Advisory urgency & human disposition recommendation for one draft request."""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    item_id: UUID
    bin_id: UUID
    urgency_score: Decimal
    recommended_disposition: str
    disposition_confidence: Decimal
    peer_excess_available: bool


class ReplenishmentAiPrioritizeResponse(BaseModel):
    """``POST /v1/replenishment/requests/ai-prioritize``."""

    model_config = ConfigDict(extra="forbid")

    source: str
    degraded: bool
    degraded_reason: str | None = None
    drafts_evaluated: int
    items: list[PrioritizedDraftItemResponse]
    latency_ms: int
