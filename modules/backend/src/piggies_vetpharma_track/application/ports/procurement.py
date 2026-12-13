"""Port: suppliers and purchase orders (FR-3.1 / FR-3.3 / FR-9.3)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    DEFAULT_TOTAL_FORMULA,
    ReceiptTotalFormula,
)


@dataclass(frozen=True, slots=True)
class SupplierContactRecord:
    """Optional supplier contact. Phone, email, and webpage are the channels."""

    name: str | None
    phone: str | None
    email: str | None
    webpage: str | None
    is_primary: bool


@dataclass(frozen=True, slots=True)
class SupplierIdentifierTypeRecord:
    """Configurable kind of identification number."""

    id: UUID
    code: str
    name: str
    data_type: str
    is_active: bool
    name_es: str | None = None


@dataclass(frozen=True, slots=True)
class SupplierSnapshot:
    """class SupplierSnapshot."""

    id: UUID
    code: str
    name: str
    is_active: bool
    identification_number: str | None = None
    industry: str | None = None
    contacts: tuple[SupplierContactRecord, ...] = ()
    identifier_type_id: UUID | None = None
    identifier_type_code: str | None = None
    identifier_type_name: str | None = None
    identifier_type_name_es: str | None = None
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    receipt_total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA


@dataclass(frozen=True, slots=True)
class CreateSupplierRequest:
    """class CreateSupplierRequest."""

    code: str
    name: str
    created_by_user_id: UUID | None = None
    identification_number: str | None = None
    industry: str | None = None
    contacts: tuple[SupplierContactRecord, ...] = ()
    identifier_type_id: UUID | None = None
    receipt_total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA


@dataclass(frozen=True, slots=True)
class UpdateSupplierRequest:
    """Partial supplier update; omitted fields stay unchanged.

    ``identification_number`` is written only when ``set_identification_number``
    is true, including clearing it with None. ``industry`` follows the same
    rule via ``set_industry``. ``contacts`` replaces the set
    when it is not None; an empty tuple clears every contact.
    ``identifier_type_id`` is written only when ``set_identifier_type`` is true.
    """

    name: str | None = None
    is_active: bool | None = None
    identification_number: str | None = None
    set_identification_number: bool = False
    industry: str | None = None
    set_industry: bool = False
    contacts: tuple[SupplierContactRecord, ...] | None = None
    identifier_type_id: UUID | None = None
    set_identifier_type: bool = False
    receipt_total_formula: ReceiptTotalFormula | None = None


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
    invoice_date: date | None = None
    created_by_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class PurchaseOrderLineReceiptSnapshot:
    """One append-only receive fact and its ledger movement (FR-3.3 / FR-4.3)."""

    receipt_id: UUID
    quantity: Decimal
    qty_uom: str
    received_at: datetime
    input_transaction_id: UUID | None
    already_corrected: bool = False


# pylint: disable-next=too-many-instance-attributes
@dataclass(frozen=True, slots=True)
class PurchaseOrderLineAnchor:
    """Minimal line pointer for auth before correction writes."""

    line_id: UUID
    purchase_order_id: UUID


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
    receipts: tuple[PurchaseOrderLineReceiptSnapshot, ...] = ()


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
    created_at: datetime | None = None
    invoice_date: date | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    receipt_filename: str | None = None
    line_count: int = 0
    # Populated only when the list call asks for ``include_lines`` (avoids N+1 detail GETs).
    lines: tuple[PurchaseOrderLineSnapshot, ...] | None = None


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
    created_at: datetime | None = None
    invoice_date: date | None = None
    author_email: str | None = None
    author_display_name: str | None = None


class ProcurementRepository(Protocol):
    """Tenant-scoped supplier and purchase-order reads/writes."""

    def list_suppliers(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_profile: bool = False,
    ) -> PageResult[SupplierSnapshot]: ...

    def list_supplier_industries(self, *, tenant_id: UUID) -> tuple[str, ...]: ...

    def list_supplier_identifier_types(self, *, tenant_id: UUID) -> tuple[SupplierIdentifierTypeRecord, ...]: ...

    def create_supplier_identifier_type(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        data_type: str,
        name_es: str | None = None,
    ) -> SupplierIdentifierTypeRecord: ...

    def update_supplier_identifier_type(
        self,
        *,
        tenant_id: UUID,
        type_id: UUID,
        is_active: bool | None = None,
        name: str | None = None,
        name_es: str | None = None,
        set_name_es: bool = False,
    ) -> SupplierIdentifierTypeRecord: ...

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

    def delete_supplier(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
    ) -> None: ...

    def list_purchase_orders(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_lines: bool = False,
        site_ids: Collection[UUID] | None = None,
    ) -> PageResult[PurchaseOrderSummary]: ...

    def get_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
    ) -> PurchaseOrderDetail: ...

    def get_purchase_order_line_anchor(
        self,
        *,
        tenant_id: UUID,
        purchase_order_line_id: UUID,
    ) -> PurchaseOrderLineAnchor: ...

    def find_purchase_order_by_number(
        self,
        *,
        tenant_id: UUID,
        po_number: str,
    ) -> PurchaseOrderDetail | None: ...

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
        invoice_date: date | None,
        destination_site_id: UUID | None = None,
        fields: frozenset[str] = frozenset(),
    ) -> PurchaseOrderDetail: ...

    def record_invoice_date(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        invoice_date: date,
    ) -> None: ...

    def append_draft_lines(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        lines: tuple[PurchaseOrderLineInput, ...],
    ) -> None:
        """Add lines missing from an unconfirmed order. An item already on the order is skipped."""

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

    def get_supplier_receipt_total_formula(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
    ) -> ReceiptTotalFormula: ...
