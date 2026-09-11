"""Port for linked ledger corrections (FR-4.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CorrectLedgerEntryRequest:
    """Fully reverse one existing ledger row with a linked offsetting insert."""

    original_transaction_id: UUID
    occurred_at: datetime
    actor_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CorrectLedgerEntryResult:
    """Identifiers for the correction row."""

    correction_transaction_id: UUID
    original_transaction_id: UUID
    quantity: Decimal


class LedgerCorrector(Protocol):
    """Append a linked offsetting ledger entry; never UPDATE/DELETE."""

    def correct(
        self,
        *,
        tenant_id: UUID,
        request: CorrectLedgerEntryRequest,
    ) -> CorrectLedgerEntryResult:
        """Validate and insert; caller commits the surrounding Unit of Work."""
