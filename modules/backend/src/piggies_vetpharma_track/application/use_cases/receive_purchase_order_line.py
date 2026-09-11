"""Receive a purchase-order line into a traceable lot + ledger entry (FR-3.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import (
    LocationScopeRef,
    LocationSiteResolver,
)
from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import (
    PurchaseOrderLineReceiver,
    ReceiptValuation,
    ReceivePurchaseOrderLineRequest,
    ReceivePurchaseOrderLineResult,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.procurement.errors import ActualCostRequiredError


@dataclass(frozen=True, slots=True)
class ReceivePurchaseOrderLineCommand:
    """Application command: receive quantity of a PO line into a bin as a new lot."""

    purchase_order_line_id: UUID
    bin_id: UUID
    valuation: ReceiptValuation
    lot_code: str
    received_at: datetime
    expiry_date: date | None = None
    actor_user_id: UUID | None = None


class ReceivePurchaseOrderLineHandler:
    """Orchestrate FR-3.2 receive inside one Unit of Work."""

    def __init__(
        self,
        *,
        receiver: PurchaseOrderLineReceiver,
        locations: LocationSiteResolver,
        uow: UnitOfWork,
    ) -> None:
        self._receiver = receiver
        self._locations = locations
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ReceivePurchaseOrderLineCommand,
    ) -> ReceivePurchaseOrderLineResult:
        """Fail closed on missing actual cost; resolve bin site via the location port.

        Site-vs-PO destination checks and medical expiry live in the receiver /
        domain layer so persistence adapters can enforce the same rules in tests.
        """
        currency = command.valuation.currency.strip().upper()
        if command.valuation.unit_cost < 0 or len(currency) != 3:
            raise ActualCostRequiredError()

        # Ensure the bin exists in-tenant before writing (raises LocationScopeError).
        self._locations.resolve_site_id(
            tenant_id=tenant_id,
            location=LocationScopeRef(bin_id=command.bin_id),
        )

        try:
            result = self._receiver.receive(
                tenant_id=tenant_id,
                request=ReceivePurchaseOrderLineRequest(
                    purchase_order_line_id=command.purchase_order_line_id,
                    bin_id=command.bin_id,
                    valuation=ReceiptValuation(
                        quantity=command.valuation.quantity,
                        qty_uom=command.valuation.qty_uom.strip(),
                        unit_cost=command.valuation.unit_cost,
                        currency=currency,
                    ),
                    lot_code=command.lot_code.strip(),
                    received_at=command.received_at,
                    expiry_date=command.expiry_date,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
