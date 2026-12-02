"""SQLAlchemy adapter: atomic PO-line receive into lot + ledger (FR-3.2)."""

from __future__ import annotations

import uuid
from datetime import date
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import (
    ReceivePurchaseOrderLineRequest,
    ReceivePurchaseOrderLineResult,
)
from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_RECEIPT,
    assert_signed_quantity_for_movement,
)
from piggies_vetpharma_track.domain.lots import require_medical_lot_expiry
from piggies_vetpharma_track.domain.procurement.errors import (
    PurchaseOrderLineCancelledError,
    PurchaseOrderLineNotFoundError,
    PurchaseOrderNotConfirmedError,
    ReceiveBinOutsideDestinationSiteError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineReceipt,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import (
    SqlAlchemyOutboxWriter,
)


class SqlAlchemyPurchaseOrderLineReceiver:
    """Insert inventory_lot, receipt fact, and positive input_transaction together."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_line_item_id(self, *, tenant_id: UUID, purchase_order_line_id: UUID) -> UUID | None:
        """Return item_id for a PO line, or None when absent."""
        return self._session.execute(
            select(PurchaseOrderLine.item_id).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.id == purchase_order_line_id,
            )
        ).scalar_one_or_none()

    def get_line_order_dating(
        self,
        *,
        tenant_id: UUID,
        purchase_order_line_id: UUID,
    ) -> tuple[str, date | None] | None:
        """Return ``(po_number, invoice_date)`` of the line's order, or None when absent."""
        row = self._session.execute(
            select(PurchaseOrder.po_number, PurchaseOrder.invoice_date)
            .join(
                PurchaseOrderLine,
                and_(
                    PurchaseOrderLine.tenant_id == PurchaseOrder.tenant_id,
                    PurchaseOrderLine.purchase_order_id == PurchaseOrder.id,
                ),
            )
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.id == purchase_order_line_id,
            )
        ).one_or_none()
        return None if row is None else (row[0], row[1])

    def receive(
        self,
        *,
        tenant_id: UUID,
        request: ReceivePurchaseOrderLineRequest,
    ) -> ReceivePurchaseOrderLineResult:
        """function receive."""
        line = self._session.execute(
            select(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.id == request.purchase_order_line_id,
            )
            .options(
                selectinload(PurchaseOrderLine.purchase_order),
                selectinload(PurchaseOrderLine.inventory_item),
            )
            .with_for_update()
        ).scalar_one_or_none()
        if line is None:
            raise PurchaseOrderLineNotFoundError()
        if line.cancelled_at is not None:
            raise PurchaseOrderLineCancelledError()
        if line.purchase_order.confirmed_at is None:
            raise PurchaseOrderNotConfirmedError()

        bin_site_id = self._session.execute(
            select(Barn.site_id)
            .select_from(Bin)
            .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
            .join(Barn, (Barn.tenant_id == Pen.tenant_id) & (Barn.id == Pen.barn_id))
            .where(Bin.tenant_id == tenant_id, Bin.id == request.bin_id)
        ).scalar_one_or_none()
        if bin_site_id is None:
            raise ReceiveBinOutsideDestinationSiteError(
                message="Receive bin not found in tenant",
                details={"bin_id": str(request.bin_id)},
            )
        if bin_site_id != line.purchase_order.destination_site_id:
            raise ReceiveBinOutsideDestinationSiteError(
                details={
                    "bin_id": str(request.bin_id),
                    "destination_site_id": str(line.purchase_order.destination_site_id),
                    "bin_site_id": str(bin_site_id),
                },
            )

        if request.enforce_medical_expiry:
            require_medical_lot_expiry(
                item_class=line.inventory_item.item_class,
                expiry_date=request.expiry_date,
            )
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_RECEIPT,
            quantity=request.valuation.quantity,
        )

        lot_id = uuid.uuid4()
        receipt_id = uuid.uuid4()
        txn_id = uuid.uuid4()

        lot = InventoryLot(
            tenant_id=tenant_id,
            id=lot_id,
            item_id=line.item_id,
            bin_id=request.bin_id,
            purchase_order_line_id=line.id,
            lot_code=request.lot_code,
            expiry_date=request.expiry_date,
            received_at=request.received_at,
        )
        self._session.add(lot)
        self._session.flush()

        receipt = PurchaseOrderLineReceipt(
            tenant_id=tenant_id,
            id=receipt_id,
            purchase_order_line_id=line.id,
            inventory_lot_id=lot_id,
            quantity=request.valuation.quantity,
            qty_uom=request.valuation.qty_uom,
            unit_cost=request.valuation.unit_cost,
            currency=request.valuation.currency,
            received_at=request.received_at,
        )
        self._session.add(receipt)
        self._session.flush()

        txn = InputTransaction(
            tenant_id=tenant_id,
            id=txn_id,
            item_id=line.item_id,
            bin_id=request.bin_id,
            lot_id=lot_id,
            movement_type=MOVEMENT_TYPE_RECEIPT,
            quantity=request.valuation.quantity,
            quantity_uom=request.valuation.qty_uom,
            entered_quantity=request.entered_quantity,
            entered_uom=request.entered_uom,
            conversion_factor=request.conversion_factor,
            unit_cost=request.valuation.unit_cost,
            currency=request.valuation.currency,
            occurred_at=request.received_at,
            purchase_order_line_receipt_id=receipt_id,
            actor_user_id=request.actor_user_id,
        )
        self._session.add(txn)
        self._session.flush()

        SqlAlchemyOutboxWriter(self._session).append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type="inventory.received",
                aggregate_type="input_transaction",
                aggregate_id=txn_id,
                payload={
                    "purchase_order_line_id": str(line.id),
                    "inventory_lot_id": str(lot_id),
                    "purchase_order_line_receipt_id": str(receipt_id),
                    "input_transaction_id": str(txn_id),
                    "bin_id": str(request.bin_id),
                    "quantity": str(request.valuation.quantity),
                    "quantity_uom": request.valuation.qty_uom,
                },
            ),
        )
        self._session.flush()

        return ReceivePurchaseOrderLineResult(
            inventory_lot_id=lot_id,
            purchase_order_line_receipt_id=receipt_id,
            input_transaction_id=txn_id,
        )
