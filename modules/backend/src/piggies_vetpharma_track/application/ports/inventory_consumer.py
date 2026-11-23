"""Port for FEFO consumption into the append-only ledger (FR-4.2 / FR-8.1–8.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ConsumeInventoryRequest:  # pylint: disable=too-many-instance-attributes
    """Consume a positive quantity of an item from a bin.

    When ``lot_id`` is set, only that purchased lot is drawn down. When omitted,
    allocation uses FEFO (earliest expiry, then oldest receipt).

    ``vfd_id`` is required when the item's medical subtype or reference
    product ``requires_vfd`` is
    true (FR-8.1). Non-VFD items ignore a provided ``vfd_id``.
    """

    item_id: UUID
    bin_id: UUID
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    actor_user_id: UUID | None = None
    vfd_id: UUID | None = None
    lot_id: UUID | None = None
    correlation_id: UUID | None = None
    dose_warning_threshold_ratio: Decimal = Decimal("0.8")
    entered_quantity: Decimal | None = None
    entered_uom: str | None = None
    conversion_factor: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ConsumeInventoryLeg:
    """One negative ledger row produced by FEFO consumption."""

    lot_id: UUID
    input_transaction_id: UUID
    quantity: Decimal  # negative signed quantity


@dataclass(frozen=True, slots=True)
class DoseLimitApproachingEvent:
    """Deduplicated dose-warning event emitted on the consumption path (FR-8.4)."""

    alert_id: UUID
    vfd_id: UUID
    consumed_dose: Decimal
    dose_limit: Decimal
    threshold_ratio_bps: int
    correlation_id: UUID


@dataclass(frozen=True, slots=True)
class ConsumeInventoryResult:
    """Identifiers for all consumption legs written in one Unit of Work."""

    legs: tuple[ConsumeInventoryLeg, ...]
    vfd_id: UUID | None = None
    dose_warning: DoseLimitApproachingEvent | None = None


class InventoryConsumer(Protocol):
    """Lock lots, allocate FEFO, and append consumption ledger rows."""

    def consume(
        self,
        *,
        tenant_id: UUID,
        request: ConsumeInventoryRequest,
    ) -> ConsumeInventoryResult:
        """Validate and insert; caller commits the surrounding Unit of Work."""
