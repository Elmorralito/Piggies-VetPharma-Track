"""Shared InventoryLot row locks in FEFO order (NFR-2.2 / FR-4.2)."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot


def lock_inventory_lots_fefo(
    session: Session,
    *,
    tenant_id: UUID,
    item_id: UUID | None = None,
    bin_id: UUID | None = None,
    lot_ids: Sequence[UUID] | None = None,
) -> list[InventoryLot]:
    """Lock ``inventory_lot`` rows with ``FOR UPDATE`` in deterministic FEFO order.

    Filter by ``(item_id, bin_id)`` and/or an explicit ``lot_ids`` set. At least
    one filter beyond ``tenant_id`` is required so locks stay scoped.
    """
    if item_id is None and bin_id is None and not lot_ids:
        raise ValueError("lock_inventory_lots_fefo requires item_id/bin_id and/or lot_ids")

    stmt: Select[tuple[InventoryLot]] = select(InventoryLot).where(InventoryLot.tenant_id == tenant_id)
    if item_id is not None:
        stmt = stmt.where(InventoryLot.item_id == item_id)
    if bin_id is not None:
        stmt = stmt.where(InventoryLot.bin_id == bin_id)
    if lot_ids is not None:
        stmt = stmt.where(InventoryLot.id.in_(list(lot_ids)))

    return list(
        session.execute(
            stmt.order_by(
                InventoryLot.expiry_date.asc().nulls_last(),
                InventoryLot.received_at.asc(),
                InventoryLot.id.asc(),
            ).with_for_update()
        )
        .scalars()
        .all()
    )


def lot_ledger_balances(
    session: Session,
    *,
    tenant_id: UUID,
    item_id: UUID,
    bin_id: UUID,
    lot_ids: Sequence[UUID],
) -> dict[UUID, Decimal]:
    """Sum signed ledger quantities per lot for already-locked lot ids."""
    if not lot_ids:
        return {}
    rows = session.execute(
        select(
            InputTransaction.lot_id,
            func.coalesce(func.sum(InputTransaction.quantity), 0),
        )
        .where(
            InputTransaction.tenant_id == tenant_id,
            InputTransaction.bin_id == bin_id,
            InputTransaction.item_id == item_id,
            InputTransaction.lot_id.in_(list(lot_ids)),
        )
        .group_by(InputTransaction.lot_id)
    ).all()
    return {lot_id: Decimal(str(total)) for lot_id, total in rows if lot_id is not None}
