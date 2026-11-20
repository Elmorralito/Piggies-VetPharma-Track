"""Ports for audited purchase-order line corrections (phase 2)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PurchaseOrderLineCorrectionView:
    line_id: UUID
    line_number: int
    item_id: UUID
    item_code: str
    item_name: str
    qty_ordered: Decimal
    qty_received: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str
    cancelled_at: datetime | None
    can_edit_pricing: bool
    can_adjust_qty: bool
    can_cancel_line: bool
    can_substitute_item: bool


@dataclass(frozen=True, slots=True)
class CorrectPurchaseOrderLineRequest:
    purchase_order_line_id: UUID
    reason: str
    qty_ordered: Decimal | None
    unit_cost: Decimal | None
    currency: str | None
    qty_uom: str | None
    item_id: UUID | None
    cancel_line: bool
    fields: frozenset[str]


@dataclass(frozen=True, slots=True)
class CorrectPurchaseOrderLineResult:
    correction_id: UUID
    purchase_order_line_id: UUID
    purchase_order_id: UUID
    fields_changed: tuple[str, ...]


class PurchaseOrderLineCorrectionReader(Protocol):
    def list_lines_for_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
    ) -> tuple[PurchaseOrderLineCorrectionView, ...]: ...


class PurchaseOrderLineMetadataCorrector(Protocol):
    def correct(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: CorrectPurchaseOrderLineRequest,
    ) -> CorrectPurchaseOrderLineResult: ...
