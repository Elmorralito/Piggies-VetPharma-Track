"""Port for atomic PO-line receiving into lot + ledger (FR-3.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ReceiptValuation:
    """Actual quantity and cost captured at receipt time (not copied from the PO)."""

    quantity: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class ReceivePurchaseOrderLineRequest:  # pylint: disable=too-many-instance-attributes
    """Facts required to receive one PO line into a bin as a new lot."""

    purchase_order_line_id: UUID
    bin_id: UUID
    valuation: ReceiptValuation
    lot_code: str
    received_at: datetime
    expiry_date: date | None = None
    actor_user_id: UUID | None = None
    # Off only for the automatic receipt, where no one is present to type an expiry date.
    enforce_medical_expiry: bool = True
    entered_quantity: Decimal | None = None
    entered_uom: str | None = None
    conversion_factor: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ReceivePurchaseOrderLineResult:
    """Identifiers created by one atomic receive."""

    inventory_lot_id: UUID
    purchase_order_line_receipt_id: UUID
    input_transaction_id: UUID


class PurchaseOrderLineReceiver(Protocol):
    """Persist lot + receipt fact + positive ledger entry in one Unit of Work."""

    def receive(
        self,
        *,
        tenant_id: UUID,
        request: ReceivePurchaseOrderLineRequest,
    ) -> ReceivePurchaseOrderLineResult:
        """Validate and insert; caller commits the surrounding Unit of Work."""
