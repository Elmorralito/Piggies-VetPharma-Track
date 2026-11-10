"""SQLAlchemy adapter: receive a confirmed purchase order at its site without a separate step."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import (
    ReceiptValuation,
    ReceivePurchaseOrderLineRequest,
)
from piggies_vetpharma_track.domain.location.errors import DEFAULT_BIN_CODE
from piggies_vetpharma_track.domain.procurement.errors import ReceiveBinOutsideDestinationSiteError
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineReceipt,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptDocumentBundle,
    ReceiptImport,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_line_receiver import (
    SqlAlchemyPurchaseOrderLineReceiver,
)

_LOT_CODE_BASE = 48


class SqlAlchemyPurchaseOrderAutoReceiver:
    """Receive each active line's open quantity into the site's default bin."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._receiver = SqlAlchemyPurchaseOrderLineReceiver(session)

    def receive_all(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        received_at: datetime,
        actor_user_id: UUID | None,
    ) -> int:
        """Receive the open quantity of every active line at the destination site."""
        po = self._session.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.id == purchase_order_id,
            )
        ).scalar_one()
        lines = (
            self._session.execute(
                select(PurchaseOrderLine)
                .where(
                    PurchaseOrderLine.tenant_id == tenant_id,
                    PurchaseOrderLine.purchase_order_id == po.id,
                    PurchaseOrderLine.cancelled_at.is_(None),
                )
                .order_by(PurchaseOrderLine.line_number)
            )
            .scalars()
            .all()
        )
        bin_id: UUID | None = None
        received = 0
        for line in lines:
            open_qty = line.qty_ordered - self._received_qty(tenant_id=tenant_id, line_id=line.id)
            if open_qty <= Decimal(0):
                continue
            if bin_id is None:
                bin_id = self._receiving_bin(tenant_id=tenant_id, po=po)
            self._receiver.receive(
                tenant_id=tenant_id,
                request=ReceivePurchaseOrderLineRequest(
                    purchase_order_line_id=line.id,
                    bin_id=bin_id,
                    valuation=ReceiptValuation(
                        quantity=open_qty,
                        qty_uom=line.qty_uom,
                        unit_cost=line.unit_cost,
                        currency=line.currency,
                    ),
                    lot_code=_lot_code(po.po_number, line.line_number),
                    received_at=received_at,
                    expiry_date=None,
                    actor_user_id=actor_user_id,
                    enforce_medical_expiry=False,
                ),
            )
            received += 1
        return received

    def _received_qty(self, *, tenant_id: UUID, line_id: UUID) -> Decimal:
        total = self._session.execute(
            select(func.coalesce(func.sum(PurchaseOrderLineReceipt.quantity), 0)).where(
                PurchaseOrderLineReceipt.tenant_id == tenant_id,
                PurchaseOrderLineReceipt.purchase_order_line_id == line_id,
            )
        ).scalar_one()
        return Decimal(total)

    def _receiving_bin(self, *, tenant_id: UUID, po: PurchaseOrder) -> UUID:
        """The barn chosen in receipt intake when there is one, else the site's first default bin."""
        barn_id = self._intake_barn(tenant_id=tenant_id, po_number=po.po_number)
        query = (
            select(Bin.id)
            .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
            .join(Barn, (Barn.tenant_id == Pen.tenant_id) & (Barn.id == Pen.barn_id))
            .where(
                Bin.tenant_id == tenant_id,
                Barn.site_id == po.destination_site_id,
                Bin.is_active.is_(True),
                Bin.deleted_at.is_(None),
                Pen.is_active.is_(True),
                Pen.deleted_at.is_(None),
                Barn.is_active.is_(True),
                Barn.deleted_at.is_(None),
            )
            .order_by((Bin.code == DEFAULT_BIN_CODE).desc(), Barn.code, Pen.code, Bin.code)
            .limit(1)
        )
        if barn_id is not None:
            found = self._session.scalar(query.where(Barn.id == barn_id))
            if found is not None:
                return found
        found = self._session.scalar(query)
        if found is None:
            raise ReceiveBinOutsideDestinationSiteError(
                message="The destination site has no active bin to receive into",
                details={"destination_site_id": str(po.destination_site_id)},
            )
        return found

    def _intake_barn(self, *, tenant_id: UUID, po_number: str) -> UUID | None:
        """Receipt-intake orders carry the document hash as their number."""
        return self._session.scalar(
            select(ReceiptImport.destination_barn_id)
            .join(
                ReceiptDocumentBundle,
                (ReceiptDocumentBundle.tenant_id == ReceiptImport.tenant_id)
                & (ReceiptDocumentBundle.id == ReceiptImport.source_bundle_id),
            )
            .where(ReceiptImport.tenant_id == tenant_id, ReceiptDocumentBundle.sha256 == po_number)
            .order_by(ReceiptImport.created_at.desc())
            .limit(1)
        )


def _lot_code(po_number: str, line_number: int) -> str:
    return f"{po_number[:_LOT_CODE_BASE]}-L{line_number}"
