"""HTTP schemas for unified operational search."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GlobalSearchHitResponse(BaseModel):
    """One typed result; the client maps ``kind`` to a deep link or action."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    id: UUID
    title: str
    subtitle: str
    occurred_at: datetime | None = None
    status: str | None = None
    site_id: UUID | None = None
    item_id: UUID | None = None
    bin_id: UUID | None = None
    quantity: Decimal | None = None
    quantity_uom: str | None = None
    actor_email: str | None = None
    actor_display_name: str | None = None
    flags: list[str] = Field(default_factory=list)


class GlobalSearchResponse(BaseModel):
    """Interleaved hits plus the kinds that were searched."""

    model_config = ConfigDict(extra="forbid")

    q: str
    kinds: list[str] = Field(default_factory=list)
    # Working-bin bias actually applied (``None`` when outside the caller's horizon).
    bin_id: UUID | None = None
    # Explicit site filter echoed back.
    site_id: UUID | None = None
    # Sites the caller may read from; ``None`` means tenant-wide.
    site_ids: list[UUID] | None = None
    limit: int
    items: list[GlobalSearchHitResponse] = Field(default_factory=list)
