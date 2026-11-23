"""Paired-leg invariant for completed stock transfers (FR-5.1)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_TRANSFER_IN,
    MOVEMENT_TYPE_TRANSFER_OUT,
)
from piggies_vetpharma_track.domain.transfers.errors import (
    SameBinTransferError,
    UnpairedTransferLegsError,
)


@dataclass(frozen=True, slots=True)
class TransferLegFact:
    """Minimal ledger facts needed to validate a transfer leg."""

    transaction_id: UUID
    movement_type: str
    item_id: UUID
    bin_id: UUID
    lot_id: UUID | None
    quantity: Decimal


def assert_distinct_bins(*, source_bin_id: UUID, destination_bin_id: UUID) -> None:
    """Reject no-op same-bin transfers."""
    if source_bin_id == destination_bin_id:
        raise SameBinTransferError()


def assert_paired_transfer_legs(  # pylint: disable=too-many-arguments
    *,
    item_id: UUID,
    source_bin_id: UUID,
    destination_bin_id: UUID,
    lot_id: UUID,
    quantity: Decimal,
    outbound: TransferLegFact,
    inbound: TransferLegFact,
    inbound_lot_parent_id: UUID | None = None,
) -> None:
    """Require exactly one transfer_out and one transfer_in that mirror each other.

    Full transfers share ``lot_id`` on both legs. Partial lot-split transfers use
    ``lot_id`` on the outbound leg and a child lot whose ``parent_lot_id == lot_id``
    on the inbound leg.
    """
    if quantity <= 0:
        raise UnpairedTransferLegsError(
            message="Transfer quantity must be positive",
            details={"quantity": str(quantity)},
        )
    if outbound.transaction_id == inbound.transaction_id:
        raise UnpairedTransferLegsError(
            message="Outbound and inbound legs must be distinct transactions",
            details={
                "outbound_transaction_id": str(outbound.transaction_id),
                "inbound_transaction_id": str(inbound.transaction_id),
            },
        )
    if outbound.movement_type != MOVEMENT_TYPE_TRANSFER_OUT:
        raise UnpairedTransferLegsError(
            details={"outbound_movement_type": outbound.movement_type},
        )
    if inbound.movement_type != MOVEMENT_TYPE_TRANSFER_IN:
        raise UnpairedTransferLegsError(
            details={"inbound_movement_type": inbound.movement_type},
        )
    if outbound.item_id != item_id or inbound.item_id != item_id:
        raise UnpairedTransferLegsError(
            details={
                "expected_item_id": str(item_id),
                "outbound_item_id": str(outbound.item_id),
                "inbound_item_id": str(inbound.item_id),
            },
        )
    if outbound.bin_id != source_bin_id or inbound.bin_id != destination_bin_id:
        raise UnpairedTransferLegsError(
            details={
                "source_bin_id": str(source_bin_id),
                "destination_bin_id": str(destination_bin_id),
                "outbound_bin_id": str(outbound.bin_id),
                "inbound_bin_id": str(inbound.bin_id),
            },
        )
    inbound_is_split_child = inbound.lot_id is not None and inbound.lot_id != lot_id and inbound_lot_parent_id == lot_id
    if outbound.lot_id != lot_id or (inbound.lot_id != lot_id and not inbound_is_split_child):
        raise UnpairedTransferLegsError(
            details={
                "expected_lot_id": str(lot_id),
                "outbound_lot_id": str(outbound.lot_id) if outbound.lot_id else None,
                "inbound_lot_id": str(inbound.lot_id) if inbound.lot_id else None,
            },
        )
    if outbound.quantity != -quantity or inbound.quantity != quantity:
        raise UnpairedTransferLegsError(
            details={
                "expected_quantity": str(quantity),
                "outbound_quantity": str(outbound.quantity),
                "inbound_quantity": str(inbound.quantity),
            },
        )
