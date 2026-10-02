"""HTTP schemas for linked ledger corrections (FR-4.3)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CorrectLedgerEntryRequestBody(BaseModel):
    """Fully reverse one existing ledger row with a linked offsetting insert."""

    model_config = ConfigDict(extra="forbid")

    original_transaction_id: UUID
    occurred_at: datetime | None = None


class CorrectLedgerEntryResponse(BaseModel):
    """Identifiers for the correction row."""

    model_config = ConfigDict(extra="forbid")

    correction_transaction_id: UUID
    original_transaction_id: UUID
    quantity: Decimal


class LedgerTransactionSearchHitResponse(BaseModel):
    """One ledger row candidate for correction picking."""

    model_config = ConfigDict(extra="forbid")

    transaction_id: UUID
    movement_type: str
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    item_id: UUID
    item_code: str
    item_name: str
    bin_id: UUID
    bin_code: str
    lot_id: UUID | None = None
    lot_code: str | None = None
    actor_user_id: UUID | None = None
    actor_email: str | None = None
    actor_display_name: str | None = None
    already_corrected: bool = False


class LedgerTransactionSearchResponse(BaseModel):
    """Bounded search results for the corrections typeahead."""

    model_config = ConfigDict(extra="forbid")

    q: str
    items: list[LedgerTransactionSearchHitResponse] = Field(default_factory=list)
    limit: int
