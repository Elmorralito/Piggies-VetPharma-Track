"""Query live withdrawal clearance for an animal group and product (FR-8.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.withdrawal_clearance import (
    WithdrawalClearanceQuery,
    WithdrawalClearanceRequest,
    WithdrawalClearanceResult,
)


@dataclass(frozen=True, slots=True)
class QueryWithdrawalClearanceCommand:
    """Application command: ask whether a group is clear of a medicated product."""

    animal_group_id: UUID
    item_id: UUID
    as_of: datetime


class QueryWithdrawalClearanceHandler:
    """FR-8.3 read path — no Unit of Work writes, no cache."""

    def __init__(self, *, query: WithdrawalClearanceQuery) -> None:
        self._query = query

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: QueryWithdrawalClearanceCommand,
    ) -> WithdrawalClearanceResult:
        """Derive clearance from current ledger facts on every call."""
        return self._query.query(
            tenant_id=tenant_id,
            request=WithdrawalClearanceRequest(
                animal_group_id=command.animal_group_id,
                item_id=command.item_id,
                as_of=command.as_of,
            ),
        )
