"""Stock transfers: paired ledger legs and status machine."""

from piggies_vetpharma_track.domain.transfers.errors import (
    FullLotTransferRequiredError,
    PartialTransferNotAllowedError,
    SameBinTransferError,
    TransferDomainError,
    TransferNotFoundError,
    TransferStateConflictError,
    UnpairedTransferLegsError,
)
from piggies_vetpharma_track.domain.transfers.pairing import (
    TransferLegFact,
    assert_distinct_bins,
    assert_paired_transfer_legs,
)
from piggies_vetpharma_track.domain.transfers.status import (
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_INITIATED,
    TRANSFER_STATUSES,
    assert_can_cancel,
    assert_can_complete,
    assert_can_update,
    next_status_on_cancel,
    next_status_on_complete,
)

__all__ = [
    "FullLotTransferRequiredError",
    "PartialTransferNotAllowedError",
    "STATUS_CANCELLED",
    "STATUS_COMPLETED",
    "STATUS_INITIATED",
    "TRANSFER_STATUSES",
    "SameBinTransferError",
    "TransferDomainError",
    "TransferLegFact",
    "TransferNotFoundError",
    "TransferStateConflictError",
    "UnpairedTransferLegsError",
    "assert_can_cancel",
    "assert_can_complete",
    "assert_can_update",
    "assert_distinct_bins",
    "assert_paired_transfer_legs",
    "next_status_on_cancel",
    "next_status_on_complete",
]
