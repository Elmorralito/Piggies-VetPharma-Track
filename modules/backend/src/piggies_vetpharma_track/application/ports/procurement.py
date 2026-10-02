"""Port: suppliers and purchase orders (FR-3.1 / FR-3.3 / FR-9.3)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class SupplierSnapshot:
    """class SupplierSnapshot."""

    id: UUID
    code: str
    name: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class CreateSupplierRequest:
    """class CreateSupplierRequest."""

    code: str
    name: str
    created_by_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class UpdateSupplierRequest:
    """Partial supplier update; omitted fields stay unchanged."""

    name: str | None = None
    is_active: bool | None = None


@dataclass(frozen=True, slots=True)
class PurchaseOrderLineInput:
    """class PurchaseOrderLineInput."""

    item_id: UUID
    line_number: int
    qty_ordered: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class CreatePurchaseOrderRequest:
    """class CreatePurchaseOrderRequest."""

    supplier_id: UUID
    destination_site_id: UUID
    po_number: str
    lines: tuple[PurchaseOrderLineInput, ...]
    supplier_invoice_ref: str | None = None
    created_by_user_id: UUID | None = None


# pylint: disable-next=too-many-instance-attributes
@dataclass(frozen=True, slots=True)
class PurchaseOrderLineSnapshot:
    """class PurchaseOrderLineSnapshot."""

    line_id: UUID
    line_number: int
    item_id: UUID
    qty_ordered: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str
    qty_received: Decimal
    line_status: str
    cancelled_at: datetime | None


@dataclass(frozen=True, slots=True)
class PurchaseOrderSummary:
    """Header list row with derived status (no lines)."""

    id: UUID
    supplier_id: UUID
    destination_site_id: UUID
    po_number: str
    confirmed_at: datetime | None
    status: str
    supplier_invoice_ref: str | None = None
    cancelled_at: datetime | None = None
    purchase_request_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class PurchaseOrderDetail:
    """PO header + lines with derived qty_received and statuses."""

    id: UUID
    supplier_id: UUID
    destination_site_id: UUID
    po_number: str
    confirmed_at: datetime | None
    status: str
    lines: tuple[PurchaseOrderLineSnapshot, ...]
    supplier_invoice_ref: str | None = None
    cancelled_at: datetime | None = None
    purchase_request_id: UUID | None = None


class ProcurementRepository(Protocol):
    """Tenant-scoped supplier and purchase-order reads/writes."""

    def list_suppliers(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[SupplierSnapshot]: ...

    def create_supplier(
        self,
        *,
        tenant_id: UUID,
        request: CreateSupplierRequest,
    ) -> SupplierSnapshot: ...

    def update_supplier(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        request: UpdateSupplierRequest,
    ) -> SupplierSnapshot: ...

    def list_purchase_orders(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[PurchaseOrderSummary]: ...

    def get_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
    ) -> PurchaseOrderDetail: ...

    def create_purchase_order(
        self,
        *,
        tenant_id: UUID,
        request: CreatePurchaseOrderRequest,
    ) -> PurchaseOrderDetail: ...

    def update_draft_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        supplier_invoice_ref: str | None,
    ) -> PurchaseOrderDetail: ...

    def confirm_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        confirmed_at: datetime,
    ) -> PurchaseOrderDetail: ...

    def cancel_purchase_order_line(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        line_id: UUID,
        cancelled_at: datetime,
    ) -> PurchaseOrderDetail: ...

    def cancel_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        cancelled_at: datetime,
    ) -> PurchaseOrderDetail: ...
