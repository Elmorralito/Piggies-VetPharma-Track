"""Consume inventory from a bin using deterministic FEFO (FR-4.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_consumer import (
    ConsumeInventoryRequest,
    ConsumeInventoryResult,
    InventoryConsumer,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import (
    LocationScopeRef,
    LocationSiteResolver,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class ConsumeInventoryCommand:
    """Application command: FEFO-consume quantity of an item from a bin."""

    item_id: UUID
    bin_id: UUID
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    actor_user_id: UUID | None = None


class ConsumeInventoryHandler:
    """Orchestrate FR-4.2 consumption inside one Unit of Work."""

    def __init__(
        self,
        *,
        consumer: InventoryConsumer,
        locations: LocationSiteResolver,
        uow: UnitOfWork,
    ) -> None:
        self._consumer = consumer
        self._locations = locations
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ConsumeInventoryCommand,
    ) -> ConsumeInventoryResult:
        if command.quantity <= 0:
            raise ValueError("consumption quantity must be positive")
        uom = command.quantity_uom.strip()
        if not uom:
            raise ValueError("quantity_uom must be non-empty")

        self._locations.resolve_site_id(
            tenant_id=tenant_id,
            location=LocationScopeRef(bin_id=command.bin_id),
        )

        try:
            result = self._consumer.consume(
                tenant_id=tenant_id,
                request=ConsumeInventoryRequest(
                    item_id=command.item_id,
                    bin_id=command.bin_id,
                    quantity=command.quantity,
                    quantity_uom=uom,
                    occurred_at=command.occurred_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
