"""Port: manual purchase requests (approve → convert to PO)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class PurchaseRequestLineInput:
    """class PurchaseRequestLineInput."""

    item_id: UUID
    line_number: int
    qty_requested: Decimal
    qty_uom: str


@dataclass(frozen=True, slots=True)
class CreatePurchaseRequestRequest:
    """class CreatePurchaseRequestRequest."""

    destination_site_id: UUID
    requested_by_user_id: UUID
    lines: tuple[PurchaseRequestLineInput, ...]
    note: str | None = None


@dataclass(frozen=True, slots=True)
class PurchaseRequestLineSnapshot:
    """class PurchaseRequestLineSnapshot."""

    line_id: UUID
    line_number: int
    item_id: UUID
    qty_requested: Decimal
    qty_uom: str


@dataclass(frozen=True, slots=True)
class PurchaseRequestSnapshot:
    """class PurchaseRequestSnapshot."""

    id: UUID
    destination_site_id: UUID
    status: str
    version: int
    note: str | None
    requested_by_user_id: UUID
    decided_at: datetime | None
    decided_by_user_id: UUID | None
    cancelled_at: datetime | None
    cancelled_by_user_id: UUID | None
    converted_at: datetime | None
    converted_by_user_id: UUID | None
    purchase_order_id: UUID | None
    lines: tuple[PurchaseRequestLineSnapshot, ...]


@dataclass(frozen=True, slots=True)
class DecidePurchaseRequestRequest:
    """class DecidePurchaseRequestRequest."""

    request_id: UUID
    expected_version: int
    decided_at: datetime
    decided_by_user_id: UUID


@dataclass(frozen=True, slots=True)
class CancelPurchaseRequestRequest:
    """class CancelPurchaseRequestRequest."""

    request_id: UUID
    expected_version: int
    cancelled_at: datetime
    cancelled_by_user_id: UUID


@dataclass(frozen=True, slots=True)
class ConvertPurchaseRequestLinePricing:
    """class ConvertPurchaseRequestLinePricing."""

    item_id: UUID
    line_number: int
    unit_cost: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class ConvertPurchaseRequestRequest:
    """class ConvertPurchaseRequestRequest."""

    request_id: UUID
    expected_version: int
    supplier_id: UUID
    po_number: str
    converted_at: datetime
    converted_by_user_id: UUID
    line_pricing: tuple[ConvertPurchaseRequestLinePricing, ...]
    supplier_invoice_ref: str | None = None


class PurchaseRequestRepository(Protocol):
    """class PurchaseRequestRepository."""

    def create(
        self,
        *,
        tenant_id: UUID,
        request: CreatePurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot: ...

    def get(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
    ) -> PurchaseRequestSnapshot: ...

    def list(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
    ) -> PageResult[PurchaseRequestSnapshot]: ...

    def approve(
        self,
        *,
        tenant_id: UUID,
        request: DecidePurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot: ...

    def reject(
        self,
        *,
        tenant_id: UUID,
        request: DecidePurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot: ...

    def cancel(
        self,
        *,
        tenant_id: UUID,
        request: CancelPurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot: ...

    def convert_to_purchase_order(
        self,
        *,
        tenant_id: UUID,
        request: ConvertPurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot: ...
