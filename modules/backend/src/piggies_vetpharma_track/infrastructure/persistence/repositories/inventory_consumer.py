"""SQLAlchemy adapter: FEFO consume with lot row locks (FR-4.2)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.inventory_consumer import (
    ConsumeInventoryLeg,
    ConsumeInventoryRequest,
    ConsumeInventoryResult,
)
from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_CONSUMPTION,
    assert_signed_quantity_for_movement,
)
from piggies_vetpharma_track.domain.lots import (
    LotAvailability,
    allocate_fefo,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot


class SqlAlchemyInventoryConsumer:
    """Lock candidate lots, allocate FEFO, append negative consumption rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def consume(
        self,
        *,
        tenant_id: UUID,
        request: ConsumeInventoryRequest,
    ) -> ConsumeInventoryResult:
        if request.quantity <= 0:
            raise ValueError("consumption quantity must be positive")

        # Lock lots for this item/bin in a stable order before reading balances.
        locked_lots = (
            self._session.execute(
                select(InventoryLot)
                .where(
                    InventoryLot.tenant_id == tenant_id,
                    InventoryLot.item_id == request.item_id,
                    InventoryLot.bin_id == request.bin_id,
                )
                .order_by(
                    InventoryLot.expiry_date.asc().nulls_last(),
                    InventoryLot.received_at.asc(),
                    InventoryLot.id.asc(),
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )

        balances: dict[UUID, Decimal] = {}
        if locked_lots:
            lot_ids = [lot.id for lot in locked_lots]
            rows = self._session.execute(
                select(
                    InputTransaction.lot_id,
                    func.coalesce(func.sum(InputTransaction.quantity), 0),
                )
                .where(
                    InputTransaction.tenant_id == tenant_id,
                    InputTransaction.bin_id == request.bin_id,
                    InputTransaction.item_id == request.item_id,
                    InputTransaction.lot_id.in_(lot_ids),
                )
                .group_by(InputTransaction.lot_id)
            ).all()
            balances = {lot_id: Decimal(str(total)) for lot_id, total in rows if lot_id is not None}

        available = [
            LotAvailability(
                lot_id=lot.id,
                quantity_on_hand=balances.get(lot.id, Decimal("0")),
                expiry_date=lot.expiry_date,
                received_at=lot.received_at,
            )
            for lot in locked_lots
        ]
        allocations = allocate_fefo(lots=available, quantity_needed=request.quantity)

        legs: list[ConsumeInventoryLeg] = []
        for allocation in allocations:
            signed_qty = -allocation.quantity
            assert_signed_quantity_for_movement(
                movement_type=MOVEMENT_TYPE_CONSUMPTION,
                quantity=signed_qty,
            )
            lot = next(lot for lot in locked_lots if lot.id == allocation.lot_id)
            txn_id = uuid.uuid4()
            self._session.add(
                InputTransaction(
                    tenant_id=tenant_id,
                    id=txn_id,
                    item_id=request.item_id,
                    bin_id=request.bin_id,
                    lot_id=lot.id,
                    movement_type=MOVEMENT_TYPE_CONSUMPTION,
                    quantity=signed_qty,
                    quantity_uom=request.quantity_uom,
                    occurred_at=request.occurred_at,
                    actor_user_id=request.actor_user_id,
                )
            )
            legs.append(
                ConsumeInventoryLeg(
                    lot_id=lot.id,
                    input_transaction_id=txn_id,
                    quantity=signed_qty,
                )
            )
        self._session.flush()
        return ConsumeInventoryResult(legs=tuple(legs))
