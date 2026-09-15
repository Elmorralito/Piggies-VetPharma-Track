"""Consume inventory from a bin using deterministic FEFO (FR-4.2 / FR-8.x / NFR-4.3)."""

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
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext


@dataclass(frozen=True, slots=True)
class ConsumeInventoryCommand:  # pylint: disable=too-many-instance-attributes
    """Application command: FEFO-consume quantity of an item from a bin."""

    item_id: UUID
    bin_id: UUID
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    actor_user_id: UUID | None = None
    vfd_id: UUID | None = None
    correlation_id: UUID | None = None
    dose_warning_threshold_ratio: Decimal = Decimal("0.8")


class ConsumeInventoryHandler:
    """Orchestrate FR-4.2 / FR-8 consumption inside one Unit of Work."""

    def __init__(
        self,
        *,
        consumer: InventoryConsumer,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._consumer = consumer
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: ConsumeInventoryCommand,
    ) -> ConsumeInventoryResult:
        if command.quantity <= 0:
            raise ValueError("consumption quantity must be positive")
        uom = command.quantity_uom.strip()
        if not uom:
            raise ValueError("quantity_uom must be non-empty")

        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
        )

        try:
            result = self._consumer.consume(
                tenant_id=context.tenant_id,
                request=ConsumeInventoryRequest(
                    item_id=command.item_id,
                    bin_id=command.bin_id,
                    quantity=command.quantity,
                    quantity_uom=uom,
                    occurred_at=command.occurred_at,
                    actor_user_id=command.actor_user_id,
                    vfd_id=command.vfd_id,
                    correlation_id=command.correlation_id,
                    dose_warning_threshold_ratio=command.dose_warning_threshold_ratio,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
