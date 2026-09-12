"""Open a physical inventory count at a bin (FR-6.1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    InventoryCountSnapshot,
    InventoryCountWriter,
    OpenInventoryCountRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class OpenInventoryCountCommand:
    """Application command: open a count header."""

    bin_id: UUID
    opened_at: datetime
    actor_user_id: UUID | None = None


class OpenInventoryCountHandler:
    """Orchestrate open inside one Unit of Work."""

    def __init__(self, *, writer: InventoryCountWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: OpenInventoryCountCommand,
    ) -> InventoryCountSnapshot:
        try:
            result = self._writer.open(
                tenant_id=tenant_id,
                request=OpenInventoryCountRequest(
                    bin_id=command.bin_id,
                    opened_at=command.opened_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
