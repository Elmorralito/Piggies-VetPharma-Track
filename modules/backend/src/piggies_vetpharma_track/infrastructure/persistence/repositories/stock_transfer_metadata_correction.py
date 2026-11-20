"""SQLAlchemy: transfer search + audited initiated-transfer header fixes."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, String, and_, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from piggies_vetpharma_track.application.ports.stock_transfer_metadata_correction import (
    CorrectStockTransferMetadataRequest,
    CorrectStockTransferMetadataResult,
    TransferCorrectionSearchHit,
    TransferCorrectionSearchQuery,
)
from piggies_vetpharma_track.domain.procurement.errors import (
    PurchaseOrderMetadataNoopError,
    PurchaseOrderMetadataReasonRequiredError,
)
from piggies_vetpharma_track.domain.transfers import (
    STATUS_COMPLETED,
    STATUS_INITIATED,
    assert_distinct_bins,
)
from piggies_vetpharma_track.domain.transfers.errors import (
    FullLotTransferRequiredError,
    TransferNotFoundError,
    TransferStateConflictError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import (
    StockTransfer,
    StockTransferMetadataCorrection,
)


def _lot_on_hand(
    session: Session,
    *,
    tenant_id: UUID,
    item_id: UUID,
    bin_id: UUID,
    lot_id: UUID,
) -> Decimal:
    raw = session.scalar(
        select(func.coalesce(func.sum(InputTransaction.quantity), 0)).where(
            InputTransaction.tenant_id == tenant_id,
            InputTransaction.item_id == item_id,
            InputTransaction.bin_id == bin_id,
            InputTransaction.lot_id == lot_id,
        )
    )
    return Decimal(raw or 0)


class SqlAlchemyStockTransferMetadataCorrectionQuery:
    def __init__(self, session: Session) -> None:
        self._session = session

    def search(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        query: TransferCorrectionSearchQuery,
    ) -> tuple[TransferCorrectionSearchHit, ...]:
        q = query.q.strip()
        if not q:
            return ()
        limit = max(1, min(query.limit, 50))
        source_bin = aliased(Bin)
        dest_bin = aliased(Bin)
        stmt = (
            select(
                StockTransfer.id,
                StockTransfer.status,
                StockTransfer.item_id,
                InventoryItem.code,
                InventoryItem.name,
                StockTransfer.quantity,
                StockTransfer.quantity_uom,
                StockTransfer.source_bin_id,
                source_bin.code,
                StockTransfer.destination_bin_id,
                dest_bin.code,
                StockTransfer.outbound_transaction_id,
                StockTransfer.inbound_transaction_id,
                StockTransfer.lot_id,
                StockTransfer.initiated_at,
                StockTransfer.completed_at,
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == StockTransfer.tenant_id,
                    InventoryItem.id == StockTransfer.item_id,
                ),
            )
            .join(
                source_bin,
                and_(
                    source_bin.tenant_id == StockTransfer.tenant_id,
                    source_bin.id == StockTransfer.source_bin_id,
                ),
            )
            .join(
                dest_bin,
                and_(
                    dest_bin.tenant_id == StockTransfer.tenant_id,
                    dest_bin.id == StockTransfer.destination_bin_id,
                ),
            )
            .where(StockTransfer.tenant_id == tenant_id)
        )
        if query.site_ids is not None:
            if not query.site_ids:
                return ()
            site_ids = list(query.site_ids)

            def _bin_on_site(bin_col: Any) -> ColumnElement[bool]:
                b = aliased(Bin)
                p = aliased(Pen)
                br = aliased(Barn)
                return exists(
                    select(1)
                    .select_from(b)
                    .join(
                        p,
                        and_(p.tenant_id == b.tenant_id, p.id == b.pen_id),
                    )
                    .join(
                        br,
                        and_(br.tenant_id == p.tenant_id, br.id == p.barn_id),
                    )
                    .where(
                        b.tenant_id == tenant_id,
                        b.id == bin_col,
                        br.site_id.in_(site_ids),
                    )
                )

            stmt = stmt.where(
                or_(
                    _bin_on_site(StockTransfer.source_bin_id),
                    _bin_on_site(StockTransfer.destination_bin_id),
                )
            )
        try:
            exact_uuid = UUID(q)
            stmt = stmt.where(StockTransfer.id == exact_uuid)
        except ValueError:
            pattern = f"%{q}%"
            stmt = stmt.where(
                or_(
                    InventoryItem.code.ilike(pattern),
                    InventoryItem.name.ilike(pattern),
                    source_bin.code.ilike(pattern),
                    dest_bin.code.ilike(pattern),
                    StockTransfer.id.cast(String).ilike(pattern),
                    StockTransfer.status.ilike(pattern),
                )
            )
        stmt = stmt.order_by(StockTransfer.initiated_at.desc(), StockTransfer.id.desc()).limit(limit)
        hits: list[TransferCorrectionSearchHit] = []
        for row in self._session.execute(stmt).all():
            status = row[1]
            can_edit_header = status == STATUS_INITIATED
            can_edit_completed_times = status == STATUS_COMPLETED
            on_hand: Decimal | None = None
            if can_edit_header:
                on_hand = _lot_on_hand(
                    self._session,
                    tenant_id=tenant_id,
                    item_id=row[2],
                    bin_id=row[7],
                    lot_id=row[13],
                )
            hits.append(
                TransferCorrectionSearchHit(
                    transfer_id=row[0],
                    status=status,
                    item_id=row[2],
                    item_code=row[3],
                    item_name=row[4],
                    quantity=row[5],
                    quantity_uom=row[6],
                    source_bin_id=row[7],
                    source_bin_code=row[8],
                    destination_bin_id=row[9],
                    destination_bin_code=row[10],
                    outbound_transaction_id=row[11],
                    inbound_transaction_id=row[12],
                    can_edit_header=can_edit_header,
                    can_edit_completed_times=can_edit_completed_times,
                    initiated_at=row[14],
                    completed_at=row[15],
                    source_lot_on_hand=on_hand,
                )
            )
        return tuple(hits)


class SqlAlchemyStockTransferMetadataCorrector:
    def __init__(self, session: Session) -> None:
        self._session = session

    def correct(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: CorrectStockTransferMetadataRequest,
    ) -> CorrectStockTransferMetadataResult:
        reason = request.reason.strip()
        if len(reason) < 3:
            raise PurchaseOrderMetadataReasonRequiredError()
        if not request.fields:
            raise PurchaseOrderMetadataNoopError()

        transfer = self._session.execute(
            select(StockTransfer).where(
                StockTransfer.tenant_id == tenant_id,
                StockTransfer.id == request.transfer_id,
            )
        ).scalar_one_or_none()
        if transfer is None:
            raise TransferNotFoundError(details={"transfer_id": str(request.transfer_id)})

        route_fields = {"destination_bin_id", "quantity"}
        time_fields = {"initiated_at", "completed_at"}
        if transfer.status == STATUS_INITIATED:
            if request.fields & {"completed_at"}:
                raise TransferStateConflictError(
                    "completed_at can only be corrected on completed transfers",
                    details={"status": transfer.status},
                )
        elif transfer.status == STATUS_COMPLETED:
            if request.fields & route_fields:
                raise TransferStateConflictError(
                    "Completed transfers cannot change destination or quantity here; correct stock via ledger legs",
                    details={"status": transfer.status, "fields": sorted(request.fields & route_fields)},
                )
            if not request.fields & time_fields:
                raise TransferStateConflictError(
                    "Completed transfers only allow initiated_at / completed_at corrections",
                    details={"status": transfer.status},
                )
        else:
            raise TransferStateConflictError(
                "Cancelled transfers cannot be corrected",
                details={"status": transfer.status},
            )

        before = {
            "destination_bin_id": str(transfer.destination_bin_id),
            "initiated_at": transfer.initiated_at.isoformat(),
            "completed_at": transfer.completed_at.isoformat() if transfer.completed_at else None,
            "quantity": str(transfer.quantity),
        }
        changed: list[str] = []

        if transfer.status == STATUS_INITIATED:
            if "quantity" in request.fields and request.quantity is not None:
                if request.quantity <= 0:
                    raise FullLotTransferRequiredError(
                        "Transfer quantity must be positive",
                        details={"quantity": str(request.quantity)},
                    )
                on_hand = _lot_on_hand(
                    self._session,
                    tenant_id=tenant_id,
                    item_id=transfer.item_id,
                    bin_id=transfer.source_bin_id,
                    lot_id=transfer.lot_id,
                )
                if request.quantity != on_hand:
                    raise FullLotTransferRequiredError(
                        details={
                            "requested": str(request.quantity),
                            "on_hand": str(on_hand),
                        }
                    )
                if request.quantity != transfer.quantity:
                    transfer.quantity = request.quantity
                    changed.append("quantity")

            if "destination_bin_id" in request.fields and request.destination_bin_id is not None:
                assert_distinct_bins(
                    source_bin_id=transfer.source_bin_id,
                    destination_bin_id=request.destination_bin_id,
                )
                dest = self._session.scalar(
                    select(Bin.id).where(
                        Bin.tenant_id == tenant_id,
                        Bin.id == request.destination_bin_id,
                        Bin.is_active.is_(True),
                        Bin.deleted_at.is_(None),
                    )
                )
                if dest is None:
                    raise TransferNotFoundError(
                        "Destination bin not found or inactive",
                        details={"destination_bin_id": str(request.destination_bin_id)},
                    )
                if request.destination_bin_id != transfer.destination_bin_id:
                    transfer.destination_bin_id = request.destination_bin_id
                    changed.append("destination_bin_id")

        if (
            "initiated_at" in request.fields
            and request.initiated_at is not None
            and request.initiated_at != transfer.initiated_at
        ):
            new_initiated = request.initiated_at
            compare_completed = (
                request.completed_at
                if "completed_at" in request.fields and request.completed_at is not None
                else transfer.completed_at
            )
            if compare_completed is not None and new_initiated > compare_completed:
                raise TransferStateConflictError(
                    "initiated_at cannot be later than completed_at",
                    details={
                        "initiated_at": new_initiated.isoformat(),
                        "completed_at": compare_completed.isoformat(),
                    },
                )
            transfer.initiated_at = new_initiated
            changed.append("initiated_at")

        if "completed_at" in request.fields and request.completed_at is not None:
            if transfer.completed_at is None:
                raise TransferStateConflictError(
                    "Transfer has no completed_at to correct",
                    details={"status": transfer.status},
                )
            if request.completed_at != transfer.completed_at:
                if request.completed_at < transfer.initiated_at:
                    raise TransferStateConflictError(
                        "completed_at cannot be earlier than initiated_at",
                        details={
                            "initiated_at": transfer.initiated_at.isoformat(),
                            "completed_at": request.completed_at.isoformat(),
                        },
                    )
                transfer.completed_at = request.completed_at
                changed.append("completed_at")

        if not changed:
            raise PurchaseOrderMetadataNoopError()

        after = {
            "destination_bin_id": str(transfer.destination_bin_id),
            "initiated_at": transfer.initiated_at.isoformat(),
            "completed_at": transfer.completed_at.isoformat() if transfer.completed_at else None,
            "quantity": str(transfer.quantity),
        }
        row = StockTransferMetadataCorrection(
            tenant_id=tenant_id,
            stock_transfer_id=transfer.id,
            reason=reason,
            fields_changed=changed,
            before_values=before,
            after_values=after,
            created_by_user_id=actor_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return CorrectStockTransferMetadataResult(
            correction_id=row.id,
            transfer_id=transfer.id,
            fields_changed=tuple(changed),
        )
