"""Domain unit tests for transfer pairing and status transitions."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_TRANSFER_IN,
    MOVEMENT_TYPE_TRANSFER_OUT,
)
from piggies_vetpharma_track.domain.transfers import (
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_INITIATED,
    SameBinTransferError,
    TransferLegFact,
    TransferStateConflictError,
    UnpairedTransferLegsError,
    assert_can_cancel,
    assert_can_complete,
    assert_distinct_bins,
    assert_paired_transfer_legs,
    next_status_on_cancel,
    next_status_on_complete,
)


def test_status_machine_initiated_to_completed_or_cancelled() -> None:
    assert next_status_on_complete(current_status=STATUS_INITIATED) == STATUS_COMPLETED
    assert next_status_on_cancel(current_status=STATUS_INITIATED) == STATUS_CANCELLED
    assert_can_complete(current_status=STATUS_COMPLETED)  # idempotent allow
    assert_can_cancel(current_status=STATUS_CANCELLED)


def test_cannot_complete_cancelled_or_cancel_completed() -> None:
    with pytest.raises(TransferStateConflictError):
        assert_can_complete(current_status=STATUS_CANCELLED)
    with pytest.raises(TransferStateConflictError):
        assert_can_cancel(current_status=STATUS_COMPLETED)


def test_same_bin_rejected() -> None:
    bin_id = uuid4()
    with pytest.raises(SameBinTransferError):
        assert_distinct_bins(source_bin_id=bin_id, destination_bin_id=bin_id)


def test_paired_legs_happy_path() -> None:
    item_id = uuid4()
    lot_id = uuid4()
    source = uuid4()
    dest = uuid4()
    qty = Decimal("25.000000")
    outbound_id = uuid4()
    inbound_id = uuid4()
    assert_paired_transfer_legs(
        item_id=item_id,
        source_bin_id=source,
        destination_bin_id=dest,
        lot_id=lot_id,
        quantity=qty,
        outbound=TransferLegFact(
            transaction_id=outbound_id,
            movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
            item_id=item_id,
            bin_id=source,
            lot_id=lot_id,
            quantity=-qty,
        ),
        inbound=TransferLegFact(
            transaction_id=inbound_id,
            movement_type=MOVEMENT_TYPE_TRANSFER_IN,
            item_id=item_id,
            bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
        ),
    )


def test_unpaired_legs_rejected() -> None:
    item_id = uuid4()
    lot_id = uuid4()
    source = uuid4()
    dest = uuid4()
    qty = Decimal("10")
    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
            outbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=item_id,
                bin_id=source,
                lot_id=lot_id,
                quantity=Decimal("-5"),
            ),
            inbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=qty,
            ),
        )


def test_pairing_rejects_non_positive_quantity_and_mirrored_leg_mismatches() -> None:
    item_id = uuid4()
    other_item = uuid4()
    lot_id = uuid4()
    other_lot = uuid4()
    source = uuid4()
    dest = uuid4()
    qty = Decimal("10")
    shared_tx = uuid4()

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=Decimal("0"),
            outbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=item_id,
                bin_id=source,
                lot_id=lot_id,
                quantity=Decimal("0"),
            ),
            inbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=Decimal("0"),
            ),
        )

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
            outbound=TransferLegFact(
                transaction_id=shared_tx,
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=item_id,
                bin_id=source,
                lot_id=lot_id,
                quantity=-qty,
            ),
            inbound=TransferLegFact(
                transaction_id=shared_tx,
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=qty,
            ),
        )

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
            outbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=source,
                lot_id=lot_id,
                quantity=-qty,
            ),
            inbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=qty,
            ),
        )

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
            outbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=item_id,
                bin_id=source,
                lot_id=lot_id,
                quantity=-qty,
            ),
            inbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=qty,
            ),
        )

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
            outbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=other_item,
                bin_id=source,
                lot_id=lot_id,
                quantity=-qty,
            ),
            inbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=qty,
            ),
        )

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
            outbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=-qty,
            ),
            inbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=source,
                lot_id=lot_id,
                quantity=qty,
            ),
        )

    with pytest.raises(UnpairedTransferLegsError):
        assert_paired_transfer_legs(
            item_id=item_id,
            source_bin_id=source,
            destination_bin_id=dest,
            lot_id=lot_id,
            quantity=qty,
            outbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                item_id=item_id,
                bin_id=source,
                lot_id=other_lot,
                quantity=-qty,
            ),
            inbound=TransferLegFact(
                transaction_id=uuid4(),
                movement_type=MOVEMENT_TYPE_TRANSFER_IN,
                item_id=item_id,
                bin_id=dest,
                lot_id=lot_id,
                quantity=qty,
            ),
        )


def test_transfer_error_constructors() -> None:
    from piggies_vetpharma_track.domain.transfers.errors import (
        FullLotTransferRequiredError,
        TransferNotFoundError,
    )

    assert TransferNotFoundError().error_code == "TRANSFER_NOT_FOUND"
    assert FullLotTransferRequiredError().error_code == "FULL_LOT_TRANSFER_REQUIRED"
