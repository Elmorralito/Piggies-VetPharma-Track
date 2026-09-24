"""HTTP schemas for linked ledger corrections (FR-4.3)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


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
