"""SQLAlchemy adapter: paired stock-transfer writes (FR-5.1 / FR-5.2 / FR-5.3)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.stock_transfer import (
    CancelStockTransferRequest,
    CompleteStockTransferRequest,
    InitiateStockTransferRequest,
    StockTransferSnapshot,
    TransferLegRefs,
    TransferLifecycleTimes,
    TransferQuantity,
    TransferRoute,
    UpdateStockTransferRequest,
)
from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_TRANSFER_IN,
    MOVEMENT_TYPE_TRANSFER_OUT,
    assert_signed_quantity_for_movement,
)
from piggies_vetpharma_track.domain.lots.errors import InsufficientStockError
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.domain.transfers import (
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_INITIATED,
    TransferLegFact,
    TransferNotFoundError,
    TransferStateConflictError,
    assert_can_cancel,
    assert_can_complete,
    assert_can_update,
    assert_distinct_bins,
    assert_paired_transfer_legs,
)
from piggies_vetpharma_track.domain.transfers.errors import FullLotTransferRequiredError
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import (
    SqlAlchemyOutboxWriter,
    emit_outbox,
)


def _snapshot(row: StockTransfer) -> StockTransferSnapshot:
    return StockTransferSnapshot(
        transfer_id=row.id,
        status=row.status,
        route=TransferRoute(
            item_id=row.item_id,
            lot_id=row.lot_id,
            source_bin_id=row.source_bin_id,
            destination_bin_id=row.destination_bin_id,
            amount=TransferQuantity(quantity=row.quantity, quantity_uom=row.quantity_uom),
        ),
        legs=TransferLegRefs(
            outbound_transaction_id=row.outbound_transaction_id,
            inbound_transaction_id=row.inbound_transaction_id,
        ),
        times=TransferLifecycleTimes(
            initiated_at=row.initiated_at,
            completed_at=row.completed_at,
            cancelled_at=row.cancelled_at,
        ),
    )


class SqlAlchemyStockTransferWriter:
    """Initiate headers; complete with both legs in one session; cancel by status."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(
        self,
        *,
        tenant_id: UUID,
        transfer_id: UUID,
    ) -> StockTransferSnapshot:
        """function get."""
        row = self._session.execute(
            select(StockTransfer).where(
                StockTransfer.tenant_id == tenant_id,
                StockTransfer.id == transfer_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise TransferNotFoundError(details={"transfer_id": str(transfer_id)})
        return _snapshot(row)

    def list(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
    ) -> PageResult[StockTransferSnapshot]:
        """function list."""
        limit = page.clamped_limit()
        statement = select(StockTransfer).where(StockTransfer.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(StockTransfer.status == status)
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_at = datetime.fromisoformat(parts["initiated_at"])
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    StockTransfer.initiated_at > cursor_at,
                    and_(
                        StockTransfer.initiated_at == cursor_at,
                        StockTransfer.id > cursor_id,
                    ),
                )
            )
        statement = statement.order_by(
            StockTransfer.initiated_at.asc(),
            StockTransfer.id.asc(),
        ).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor(
                {
                    "initiated_at": last.initiated_at.isoformat(),
                    "id": str(last.id),
                }
            )
        return PageResult(items=tuple(_snapshot(row) for row in page_rows), next_cursor=next_cursor)

    def initiate(
        self,
        *,
        tenant_id: UUID,
        request: InitiateStockTransferRequest,
    ) -> StockTransferSnapshot:
        """function initiate."""
        route = request.route
        assert_distinct_bins(
            source_bin_id=route.source_bin_id,
            destination_bin_id=route.destination_bin_id,
        )
        if route.amount.quantity <= 0:
            raise ValueError("transfer quantity must be positive")

        lot = self._session.execute(
            select(InventoryLot)
            .where(
                InventoryLot.tenant_id == tenant_id,
                InventoryLot.id == route.lot_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if lot is None:
            raise TransferNotFoundError(
                message="Inventory lot not found",
                details={"lot_id": str(route.lot_id)},
            )
        if lot.item_id != route.item_id:
            raise TransferNotFoundError(
                message="Lot does not belong to the requested item",
                details={
                    "lot_id": str(route.lot_id),
                    "item_id": str(route.item_id),
                    "lot_item_id": str(lot.item_id),
                },
            )
        if lot.bin_id != route.source_bin_id:
            raise TransferNotFoundError(
                message="Lot is not located at the source bin",
                details={
                    "lot_id": str(route.lot_id),
                    "source_bin_id": str(route.source_bin_id),
                    "lot_bin_id": str(lot.bin_id),
                },
            )

        # Lot row lock above + partial unique index on initiated (tenant, lot)
        # serialize concurrent reservations for the same lot.
        existing_initiated = self._session.execute(
            select(StockTransfer.id).where(
                StockTransfer.tenant_id == tenant_id,
                StockTransfer.lot_id == route.lot_id,
                StockTransfer.status == STATUS_INITIATED,
            )
        ).scalar_one_or_none()
        if existing_initiated is not None:
            raise TransferStateConflictError(
                message="An initiated transfer already exists for this lot",
                details={
                    "lot_id": str(route.lot_id),
                    "transfer_id": str(existing_initiated),
                },
            )

        on_hand = self._lot_on_hand(
            tenant_id=tenant_id,
            item_id=route.item_id,
            bin_id=route.source_bin_id,
            lot_id=route.lot_id,
        )
        if on_hand <= 0:
            raise InsufficientStockError(
                details={"lot_id": str(route.lot_id), "on_hand": str(on_hand)},
            )
        if route.amount.quantity != on_hand:
            raise FullLotTransferRequiredError(
                details={
                    "lot_id": str(route.lot_id),
                    "requested": str(route.amount.quantity),
                    "on_hand": str(on_hand),
                },
            )

        row = StockTransfer(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            status=STATUS_INITIATED,
            item_id=route.item_id,
            lot_id=route.lot_id,
            source_bin_id=route.source_bin_id,
            destination_bin_id=route.destination_bin_id,
            quantity=route.amount.quantity,
            quantity_uom=route.amount.quantity_uom.strip(),
            actor_user_id=request.actor_user_id,
            initiated_at=request.initiated_at,
        )
        self._session.add(row)
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="stock_transfer.initiated",
            aggregate_type="stock_transfer",
            aggregate_id=row.id,
            payload={
                "transfer_id": str(row.id),
                "item_id": str(row.item_id),
                "lot_id": str(row.lot_id),
                "source_bin_id": str(row.source_bin_id),
                "destination_bin_id": str(row.destination_bin_id),
                "quantity": str(row.quantity),
            },
        )
        return _snapshot(row)

    def update(
        self,
        *,
        tenant_id: UUID,
        request: UpdateStockTransferRequest,
    ) -> StockTransferSnapshot:
        """function update."""
        transfer = self._session.execute(
            select(StockTransfer)
            .where(
                StockTransfer.tenant_id == tenant_id,
                StockTransfer.id == request.transfer_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if transfer is None:
            raise TransferNotFoundError(details={"transfer_id": str(request.transfer_id)})
        assert_can_update(current_status=transfer.status)

        if request.destination_bin_id is not None:
            assert_distinct_bins(
                source_bin_id=transfer.source_bin_id,
                destination_bin_id=request.destination_bin_id,
            )
            transfer.destination_bin_id = request.destination_bin_id
        if request.initiated_at is not None:
            transfer.initiated_at = request.initiated_at

        self._session.flush()
        return _snapshot(transfer)

    def complete(
        self,
        *,
        tenant_id: UUID,
        request: CompleteStockTransferRequest,
    ) -> StockTransferSnapshot:
        """function complete."""
        transfer = self._session.execute(
            select(StockTransfer)
            .where(
                StockTransfer.tenant_id == tenant_id,
                StockTransfer.id == request.transfer_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if transfer is None:
            raise TransferNotFoundError(details={"transfer_id": str(request.transfer_id)})

        assert_can_complete(current_status=transfer.status)
        if transfer.status == STATUS_COMPLETED:
            return _snapshot(transfer)

        lot = self._session.execute(
            select(InventoryLot)
            .where(
                InventoryLot.tenant_id == tenant_id,
                InventoryLot.id == transfer.lot_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if lot is None:
            raise TransferNotFoundError(
                message="Inventory lot not found",
                details={"lot_id": str(transfer.lot_id)},
            )

        on_hand = self._lot_on_hand(
            tenant_id=tenant_id,
            item_id=transfer.item_id,
            bin_id=transfer.source_bin_id,
            lot_id=transfer.lot_id,
        )
        if on_hand < transfer.quantity:
            raise InsufficientStockError(
                details={
                    "lot_id": str(transfer.lot_id),
                    "required": str(transfer.quantity),
                    "on_hand": str(on_hand),
                },
            )
        if on_hand != transfer.quantity:
            raise FullLotTransferRequiredError(
                details={
                    "lot_id": str(transfer.lot_id),
                    "required": str(transfer.quantity),
                    "on_hand": str(on_hand),
                },
            )

        outbound_qty = -transfer.quantity
        inbound_qty = transfer.quantity
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
            quantity=outbound_qty,
        )
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_TRANSFER_IN,
            quantity=inbound_qty,
        )

        outbound_id = uuid.uuid4()
        inbound_id = uuid.uuid4()

        outbound = InputTransaction(
            tenant_id=tenant_id,
            id=outbound_id,
            item_id=transfer.item_id,
            bin_id=transfer.source_bin_id,
            lot_id=transfer.lot_id,
            movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
            quantity=outbound_qty,
            quantity_uom=transfer.quantity_uom,
            occurred_at=request.completed_at,
            actor_user_id=request.actor_user_id or transfer.actor_user_id,
        )
        self._session.add(outbound)
        self._session.flush()

        inbound = InputTransaction(
            tenant_id=tenant_id,
            id=inbound_id,
            item_id=transfer.item_id,
            bin_id=transfer.destination_bin_id,
            lot_id=transfer.lot_id,
            movement_type=MOVEMENT_TYPE_TRANSFER_IN,
            quantity=inbound_qty,
            quantity_uom=transfer.quantity_uom,
            occurred_at=request.completed_at,
            actor_user_id=request.actor_user_id or transfer.actor_user_id,
        )
        self._session.add(inbound)
        self._session.flush()

        assert_paired_transfer_legs(
            item_id=transfer.item_id,
            source_bin_id=transfer.source_bin_id,
            destination_bin_id=transfer.destination_bin_id,
            lot_id=transfer.lot_id,
            quantity=transfer.quantity,
            outbound=TransferLegFact(
                transaction_id=outbound_id,
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=transfer.item_id,
                bin_id=transfer.source_bin_id,
                lot_id=transfer.lot_id,
                quantity=outbound_qty,
            ),
            inbound=TransferLegFact(
                transaction_id=inbound_id,
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=transfer.item_id,
                bin_id=transfer.destination_bin_id,
                lot_id=transfer.lot_id,
                quantity=inbound_qty,
            ),
        )

        transfer.status = STATUS_COMPLETED
        transfer.outbound_transaction_id = outbound_id
        transfer.inbound_transaction_id = inbound_id
        transfer.completed_at = request.completed_at
        if request.actor_user_id is not None:
            transfer.actor_user_id = request.actor_user_id

        # Full-lot move: relocate the lot home bin so FEFO/consume keep working.
        lot.bin_id = transfer.destination_bin_id
        SqlAlchemyOutboxWriter(self._session).append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type="stock_transfer.completed",
                aggregate_type="stock_transfer",
                aggregate_id=transfer.id,
                payload={
                    "transfer_id": str(transfer.id),
                    "outbound_transaction_id": str(outbound_id),
                    "inbound_transaction_id": str(inbound_id),
                    "item_id": str(transfer.item_id),
                    "lot_id": str(transfer.lot_id),
                    "quantity": str(transfer.quantity),
                    "quantity_uom": transfer.quantity_uom,
                },
            ),
        )
        self._session.flush()
        return _snapshot(transfer)

    def cancel(
        self,
        *,
        tenant_id: UUID,
        request: CancelStockTransferRequest,
    ) -> StockTransferSnapshot:
        """function cancel."""
        transfer = self._session.execute(
            select(StockTransfer)
            .where(
                StockTransfer.tenant_id == tenant_id,
                StockTransfer.id == request.transfer_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if transfer is None:
            raise TransferNotFoundError(details={"transfer_id": str(request.transfer_id)})

        assert_can_cancel(current_status=transfer.status)
        if transfer.status == STATUS_CANCELLED:
            return _snapshot(transfer)

        transfer.status = STATUS_CANCELLED
        transfer.cancelled_at = request.cancelled_at
        if request.actor_user_id is not None:
            transfer.actor_user_id = request.actor_user_id
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="stock_transfer.cancelled",
            aggregate_type="stock_transfer",
            aggregate_id=transfer.id,
            payload={"transfer_id": str(transfer.id)},
        )
        self._session.flush()
        return _snapshot(transfer)

    def _lot_on_hand(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        bin_id: UUID,
        lot_id: UUID,
    ) -> Decimal:
        total = self._session.execute(
            select(func.coalesce(func.sum(InputTransaction.quantity), 0)).where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.item_id == item_id,
                InputTransaction.bin_id == bin_id,
                InputTransaction.lot_id == lot_id,
            )
        ).scalar_one()
        return Decimal(str(total))
