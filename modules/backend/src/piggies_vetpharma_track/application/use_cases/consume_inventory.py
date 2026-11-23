"""Consume inventory from a bin (FEFO or explicit purchased lot)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_consumer import (
    ConsumeInventoryLeg,
    ConsumeInventoryRequest,
    ConsumeInventoryResult,
    DoseLimitApproachingEvent,
    InventoryConsumer,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import STOCK_CONSUME
from piggies_vetpharma_track.domain.lots import ExplicitLotNotAllowedError, ExplicitLotRequiredError


@dataclass(frozen=True, slots=True)
class ConsumeInventoryCommand:  # pylint: disable=too-many-instance-attributes
    """Application command: consume quantity of an item from a bin."""

    item_id: UUID
    bin_id: UUID
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    actor_user_id: UUID | None = None
    vfd_id: UUID | None = None
    lot_id: UUID | None = None
    correlation_id: UUID | None = None
    dose_warning_threshold_ratio: Decimal = Decimal("0.8")


@dataclass(frozen=True, slots=True)
class BulkConsumeInventoryLineCommand:
    """One product line inside a bulk consume."""

    item_id: UUID
    quantity: Decimal
    quantity_uom: str
    vfd_id: UUID | None = None
    lot_id: UUID | None = None
    correlation_id: UUID | None = None
    dose_warning_threshold_ratio: Decimal = Decimal("0.8")


@dataclass(frozen=True, slots=True)
class BulkConsumeInventoryCommand:
    """Application command: consume multiple items from one bin (all-or-nothing)."""

    bin_id: UUID
    occurred_at: datetime
    lines: tuple[BulkConsumeInventoryLineCommand, ...]
    actor_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class BulkConsumeLineResult:
    """Per-line consume outcome."""

    item_id: UUID
    legs: tuple[ConsumeInventoryLeg, ...]
    vfd_id: UUID | None = None
    dose_warning: DoseLimitApproachingEvent | None = None


@dataclass(frozen=True, slots=True)
class BulkConsumeInventoryResult:
    """Aggregated bulk consume outcome (one Unit of Work)."""

    lines: tuple[BulkConsumeLineResult, ...]

    @property
    def legs(self) -> tuple[ConsumeInventoryLeg, ...]:
        """function legs."""
        return tuple(leg for line in self.lines for leg in line.legs)


class ConsumeInventoryHandler:
    """Orchestrate FR-4.2 / FR-8 consumption inside one Unit of Work."""

    def __init__(
        self,
        *,
        consumer: InventoryConsumer,
        authorizer: AuthorizeSiteScopedActionHandler,
        uom: UomCompatibilityService,
        settings: TenantSettingsRepository,
        uow: UnitOfWork,
    ) -> None:
        self._consumer = consumer
        self._authorizer = authorizer
        self._uom = uom
        self._settings = settings
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: ConsumeInventoryCommand,
    ) -> ConsumeInventoryResult:
        """function handle."""
        bulk = self.handle_bulk(
            context=context,
            command=BulkConsumeInventoryCommand(
                bin_id=command.bin_id,
                occurred_at=command.occurred_at,
                actor_user_id=command.actor_user_id,
                lines=(
                    BulkConsumeInventoryLineCommand(
                        item_id=command.item_id,
                        quantity=command.quantity,
                        quantity_uom=command.quantity_uom,
                        vfd_id=command.vfd_id,
                        lot_id=command.lot_id,
                        correlation_id=command.correlation_id,
                        dose_warning_threshold_ratio=command.dose_warning_threshold_ratio,
                    ),
                ),
            ),
        )
        line = bulk.lines[0]
        return ConsumeInventoryResult(
            legs=line.legs,
            vfd_id=line.vfd_id,
            dose_warning=line.dose_warning,
        )

    def handle_bulk(
        self,
        *,
        context: AuthContext,
        command: BulkConsumeInventoryCommand,
    ) -> BulkConsumeInventoryResult:
        """function handle_bulk."""
        if not command.lines:
            raise ValueError("bulk consume requires at least one line")

        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
            STOCK_CONSUME,
        )
        fefo_enabled = self._settings.get(tenant_id=context.tenant_id).fefo_consume_enabled

        try:
            line_results: list[BulkConsumeLineResult] = []
            for line in command.lines:
                if line.quantity <= 0:
                    raise ValueError("consumption quantity must be positive")
                uom = line.quantity_uom.strip()
                if not uom:
                    raise ValueError("quantity_uom must be non-empty")
                if fefo_enabled and line.lot_id is not None:
                    raise ExplicitLotNotAllowedError(
                        details={"item_id": str(line.item_id)},
                    )
                if not fefo_enabled and line.lot_id is None:
                    raise ExplicitLotRequiredError(
                        details={"item_id": str(line.item_id)},
                    )

                resolved, is_feed = self._uom.resolve_for_bin(
                    tenant_id=context.tenant_id,
                    item_id=line.item_id,
                    bin_id=command.bin_id,
                    quantity=line.quantity,
                    quantity_uom=uom,
                    operation="consume",
                )
                entered_quantity = (
                    resolved.entered_quantity if (is_feed or resolved.entered_uom != resolved.base_uom) else None
                )
                entered_uom = resolved.entered_uom if entered_quantity is not None else None
                conversion_factor = resolved.conversion_factor if entered_quantity is not None else None

                result = self._consumer.consume(
                    tenant_id=context.tenant_id,
                    request=ConsumeInventoryRequest(
                        item_id=line.item_id,
                        bin_id=command.bin_id,
                        quantity=resolved.base_quantity,
                        quantity_uom=resolved.base_uom,
                        occurred_at=command.occurred_at,
                        actor_user_id=command.actor_user_id,
                        vfd_id=line.vfd_id,
                        lot_id=line.lot_id,
                        correlation_id=line.correlation_id,
                        dose_warning_threshold_ratio=line.dose_warning_threshold_ratio,
                        entered_quantity=entered_quantity,
                        entered_uom=entered_uom,
                        conversion_factor=conversion_factor,
                    ),
                )
                line_results.append(
                    BulkConsumeLineResult(
                        item_id=line.item_id,
                        legs=result.legs,
                        vfd_id=result.vfd_id,
                        dose_warning=result.dose_warning,
                    ),
                )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise

        return BulkConsumeInventoryResult(lines=tuple(line_results))
