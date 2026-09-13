"""Port for live withdrawal clearance queries (FR-8.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class WithdrawalClearanceRequest:
    """Clearance question for one animal group and medicated product."""

    animal_group_id: UUID
    item_id: UUID
    as_of: datetime


@dataclass(frozen=True, slots=True)
class WithdrawalClearanceResult:
    """Clearance derived live from consumption facts in the site timezone."""

    animal_group_id: UUID
    item_id: UUID
    last_treatment_date: date | None
    clear_date: date | None
    is_clear_now: bool
    as_of_local_date: date
    timezone: str


class WithdrawalClearanceQuery(Protocol):
    """Read-only clearance derivation; never persists a "safe to ship" flag."""

    def query(
        self,
        *,
        tenant_id: UUID,
        request: WithdrawalClearanceRequest,
    ) -> WithdrawalClearanceResult:
        """Compute clearance live from ledger consumption facts."""
