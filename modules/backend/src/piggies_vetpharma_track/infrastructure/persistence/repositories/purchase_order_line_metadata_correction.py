"""SQLAlchemy: PO line correction context + audited line fixes."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.purchase_order_line_metadata_correction import (
    CorrectPurchaseOrderLineRequest,
    CorrectPurchaseOrderLineResult,
    PurchaseOrderLineCorrectionView,
)
from piggies_vetpharma_track.domain.catalog.errors import InventoryItemNotFoundError
from piggies_vetpharma_track.domain.procurement.errors import (
    PurchaseOrderAlreadyCancelledError,
    PurchaseOrderLineCancelBlockedError,
    PurchaseOrderLineItemLockedError,
    PurchaseOrderLineNotFoundError,
    PurchaseOrderLinePricingLockedError,
    PurchaseOrderLineQtyBelowReceivedError,
    PurchaseOrderMetadataNoopError,
    PurchaseOrderMetadataReasonRequiredError,
    PurchaseOrderNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineMetadataCorrection,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.procurement import _line_qty_received
from piggies_vetpharma_track.reference import require_currency


class SqlAlchemyPurchaseOrderLineCorrectionReader:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_lines_for_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
    ) -> tuple[PurchaseOrderLineCorrectionView, ...]:
        po = self._session.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.id == purchase_order_id)
            .options(selectinload(PurchaseOrder.lines).selectinload(PurchaseOrderLine.receipts))
        ).scalar_one_or_none()
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.cancelled_at is not None:
            raise PurchaseOrderAlreadyCancelledError()

        item_ids = {line.item_id for line in po.lines}
        items = {
            row.id: row
            for row in self._session.scalars(
                select(InventoryItem).where(
                    InventoryItem.tenant_id == tenant_id,
                    InventoryItem.id.in_(item_ids),
                )
            ).all()
        }
        views: list[PurchaseOrderLineCorrectionView] = []
        for line in sorted(po.lines, key=lambda row: row.line_number):
            received = _line_qty_received(line)
            item = items.get(line.item_id)
            cancelled = line.cancelled_at is not None
            views.append(
                PurchaseOrderLineCorrectionView(
                    line_id=line.id,
                    line_number=line.line_number,
                    item_id=line.item_id,
                    item_code=item.code if item else "",
                    item_name=item.name if item else "",
                    qty_ordered=line.qty_ordered,
                    qty_received=received,
                    qty_uom=line.qty_uom,
                    unit_cost=line.unit_cost,
                    currency=line.currency,
                    cancelled_at=line.cancelled_at,
                    can_edit_pricing=not cancelled and received == 0,
                    can_adjust_qty=not cancelled,
                    can_cancel_line=not cancelled and received == 0,
                    can_substitute_item=not cancelled and received == 0,
                )
            )
        return tuple(views)


class SqlAlchemyPurchaseOrderLineMetadataCorrector:
    def __init__(self, session: Session) -> None:
        self._session = session

    def correct(  # pylint: disable=too-many-branches,too-many-statements
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: CorrectPurchaseOrderLineRequest,
    ) -> CorrectPurchaseOrderLineResult:
        reason = request.reason.strip()
        if len(reason) < 3:
            raise PurchaseOrderMetadataReasonRequiredError()
        if not request.fields:
            raise PurchaseOrderMetadataNoopError()

        line = self._session.execute(
            select(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.id == request.purchase_order_line_id,
            )
            .options(
                selectinload(PurchaseOrderLine.receipts),
                selectinload(PurchaseOrderLine.purchase_order),
            )
        ).scalar_one_or_none()
        if line is None:
            raise PurchaseOrderLineNotFoundError()
        if line.purchase_order.cancelled_at is not None:
            raise PurchaseOrderAlreadyCancelledError()
        if line.cancelled_at is not None and "cancel_line" not in request.fields:
            raise PurchaseOrderMetadataNoopError()

        received = _line_qty_received(line)
        before = {
            "item_id": str(line.item_id),
            "qty_ordered": str(line.qty_ordered),
            "qty_uom": line.qty_uom,
            "unit_cost": str(line.unit_cost),
            "currency": line.currency,
            "cancelled_at": line.cancelled_at.isoformat() if line.cancelled_at else None,
        }
        changed: list[str] = []

        if "item_id" in request.fields and request.item_id is not None:
            if received > 0:
                raise PurchaseOrderLineItemLockedError()
            if line.cancelled_at is not None:
                raise PurchaseOrderMetadataNoopError()
            if request.item_id != line.item_id:
                item = self._session.scalar(
                    select(InventoryItem.id).where(
                        InventoryItem.tenant_id == tenant_id,
                        InventoryItem.id == request.item_id,
                        InventoryItem.is_active.is_(True),
                        InventoryItem.deleted_at.is_(None),
                    )
                )
                if item is None:
                    raise InventoryItemNotFoundError()
                line.item_id = request.item_id
                changed.append("item_id")

        if "qty_ordered" in request.fields and request.qty_ordered is not None:
            if line.cancelled_at is not None:
                raise PurchaseOrderMetadataNoopError()
            if request.qty_ordered <= Decimal(0):
                raise PurchaseOrderLineQtyBelowReceivedError("Ordered quantity must be positive")
            if request.qty_ordered < received:
                raise PurchaseOrderLineQtyBelowReceivedError()
            if request.qty_ordered != line.qty_ordered:
                line.qty_ordered = request.qty_ordered
                changed.append("qty_ordered")

        pricing_fields = {"unit_cost", "currency", "qty_uom"}
        if request.fields & pricing_fields:
            if received > 0:
                raise PurchaseOrderLinePricingLockedError()
            if line.cancelled_at is not None:
                raise PurchaseOrderMetadataNoopError()

        if "unit_cost" in request.fields and request.unit_cost is not None and request.unit_cost != line.unit_cost:
            if request.unit_cost < 0:
                raise PurchaseOrderLineQtyBelowReceivedError("Unit cost cannot be negative")
            line.unit_cost = request.unit_cost
            changed.append("unit_cost")

        if "currency" in request.fields and request.currency is not None:
            currency = require_currency(request.currency)
            if currency != line.currency:
                line.currency = currency
                changed.append("currency")

        if "qty_uom" in request.fields and request.qty_uom is not None:
            uom = request.qty_uom.strip()
            if uom and uom != line.qty_uom:
                line.qty_uom = uom
                changed.append("qty_uom")

        if "cancel_line" in request.fields and request.cancel_line:
            if received > 0:
                raise PurchaseOrderLineCancelBlockedError()
            if line.cancelled_at is None:
                line.cancelled_at = datetime.now(UTC)
                changed.append("cancel_line")

        if not changed:
            raise PurchaseOrderMetadataNoopError()

        after = {
            "item_id": str(line.item_id),
            "qty_ordered": str(line.qty_ordered),
            "qty_uom": line.qty_uom,
            "unit_cost": str(line.unit_cost),
            "currency": line.currency,
            "cancelled_at": line.cancelled_at.isoformat() if line.cancelled_at else None,
        }
        row = PurchaseOrderLineMetadataCorrection(
            tenant_id=tenant_id,
            purchase_order_line_id=line.id,
            reason=reason,
            fields_changed=changed,
            before_values=before,
            after_values=after,
            created_by_user_id=actor_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return CorrectPurchaseOrderLineResult(
            correction_id=row.id,
            purchase_order_line_id=line.id,
            purchase_order_id=line.purchase_order_id,
            fields_changed=tuple(changed),
        )
