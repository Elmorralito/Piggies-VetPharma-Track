"""Receive a purchase-order line into a traceable lot + ledger entry (FR-3.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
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
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import PROCUREMENT_RECEIVE
from piggies_vetpharma_track.domain.procurement.errors import ActualCostRequiredError
from piggies_vetpharma_track.domain.procurement.event_dating import default_order_event_time
from piggies_vetpharma_track.reference import require_currency


@dataclass(frozen=True, slots=True)
class ReceivePurchaseOrderLineCommand:
    """Application command: receive quantity of a PO line into a bin as a new lot."""

    purchase_order_line_id: UUID
    bin_id: UUID
    valuation: ReceiptValuation
    lot_code: str
    # None → invoice date for receipt-backed orders, else now.
    received_at: datetime | None = None
    expiry_date: date | None = None
    actor_user_id: UUID | None = None


class ReceivePurchaseOrderLineHandler:
    """Orchestrate FR-3.2 receive inside one Unit of Work.

    HTTP callers pass ``authorizer`` + ``context``. Persistence tests may omit
    the authorizer (trusted path with explicit ``tenant_id``).
    """

    def __init__(
        self,
        *,
        receiver: PurchaseOrderLineReceiver,
        locations: LocationSiteResolver,
        uow: UnitOfWork,
        authorizer: AuthorizeSiteScopedActionHandler | None = None,
        uom: UomCompatibilityService | None = None,
    ) -> None:
        self._receiver = receiver
        self._locations = locations
        self._uow = uow
        self._authorizer = authorizer
        self._uom = uom

    def handle(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        command: ReceivePurchaseOrderLineCommand,
        context: AuthContext | None = None,
    ) -> ReceivePurchaseOrderLineResult:
        """Fail closed on missing actual cost; resolve bin site via the location port.

        Site-vs-PO destination checks and medical expiry live in the receiver /
        domain layer so persistence adapters can enforce the same rules in tests.
        """
        currency = require_currency(command.valuation.currency)
        if command.valuation.unit_cost < 0:
            raise ActualCostRequiredError()

        if self._authorizer is not None:
            if context is None:
                msg = "AuthContext is required when authorizer is configured"
                raise ValueError(msg)
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
                PROCUREMENT_RECEIVE,
            )
            tenant_id = context.tenant_id
        else:
            # Ensure the bin exists in-tenant before writing (raises LocationScopeError).
            self._locations.resolve_site_id(
                tenant_id=tenant_id,
                location=LocationScopeRef(bin_id=command.bin_id),
            )

        quantity = command.valuation.quantity
        qty_uom = command.valuation.qty_uom.strip()
        unit_cost = command.valuation.unit_cost
        entered_quantity: Decimal | None = None
        entered_uom: str | None = None
        conversion_factor: Decimal | None = None
        if self._uom is not None:
            lookup_item = getattr(self._receiver, "get_line_item_id", None)
            item_id = (
                lookup_item(
                    tenant_id=tenant_id,
                    purchase_order_line_id=command.purchase_order_line_id,
                )
                if callable(lookup_item)
                else None
            )
            if item_id is not None:
                resolved, is_feed = self._uom.resolve_for_bin(
                    tenant_id=tenant_id,
                    item_id=item_id,
                    bin_id=command.bin_id,
                    quantity=quantity,
                    quantity_uom=qty_uom,
                    operation="receive",
                )
                quantity = resolved.base_quantity
                qty_uom = resolved.base_uom
                if resolved.entered_uom != resolved.base_uom and resolved.conversion_factor > 0:
                    unit_cost = (unit_cost / resolved.conversion_factor).quantize(
                        Decimal("0.000001"),
                        rounding=ROUND_HALF_EVEN,
                    )
                if is_feed or resolved.entered_uom != resolved.base_uom:
                    entered_quantity = resolved.entered_quantity
                    entered_uom = resolved.entered_uom
                    conversion_factor = resolved.conversion_factor

        received_at = command.received_at or self._default_received_at(
            tenant_id=tenant_id,
            purchase_order_line_id=command.purchase_order_line_id,
        )
        try:
            result = self._receiver.receive(
                tenant_id=tenant_id,
                request=ReceivePurchaseOrderLineRequest(
                    purchase_order_line_id=command.purchase_order_line_id,
                    bin_id=command.bin_id,
                    valuation=ReceiptValuation(
                        quantity=quantity,
                        qty_uom=qty_uom,
                        unit_cost=unit_cost,
                        currency=currency,
                    ),
                    lot_code=command.lot_code.strip(),
                    received_at=received_at,
                    expiry_date=command.expiry_date,
                    actor_user_id=command.actor_user_id,
                    entered_quantity=entered_quantity,
                    entered_uom=entered_uom,
                    conversion_factor=conversion_factor,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result

    def _default_received_at(self, *, tenant_id: UUID, purchase_order_line_id: UUID) -> datetime:
        """Invoice date for receipt-backed orders; now when the adapter cannot tell."""
        lookup = getattr(self._receiver, "get_line_order_dating", None)
        dating = (
            lookup(tenant_id=tenant_id, purchase_order_line_id=purchase_order_line_id) if callable(lookup) else None
        )
        if dating is None:
            return datetime.now(tz=UTC)
        po_number, invoice_date = dating
        return default_order_event_time(po_number=po_number, invoice_date=invoice_date)
