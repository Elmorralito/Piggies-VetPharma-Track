"""Ports for audited purchase-order header corrections (phase 1)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PurchaseOrderCorrectionSearchHit:
    purchase_order_id: UUID
    po_number: str
    status: str
    destination_site_id: UUID
    destination_site_label: str
    supplier_id: UUID
    supplier_label: str
    supplier_invoice_ref: str | None
    invoice_date: date | None
    receipt_backed: bool
    cancelled_at: datetime | None


@dataclass(frozen=True, slots=True)
class PurchaseOrderCorrectionSearchQuery:
    q: str
    site_ids: tuple[UUID, ...] | None
    limit: int


@dataclass(frozen=True, slots=True)
class CorrectPurchaseOrderMetadataRequest:
    purchase_order_id: UUID
    reason: str
    destination_site_id: UUID | None
    supplier_id: UUID | None
    invoice_date: date | None
    supplier_invoice_ref: str | None
    fields: frozenset[str]


@dataclass(frozen=True, slots=True)
class CorrectPurchaseOrderMetadataResult:
    correction_id: UUID
    purchase_order_id: UUID
    fields_changed: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SoftDeletePurchaseOrderRequest:
    purchase_order_id: UUID
    reason: str


@dataclass(frozen=True, slots=True)
class RestorePurchaseOrderRequest:
    purchase_order_id: UUID
    reason: str


class PurchaseOrderMetadataCorrectionQuery(Protocol):
    def search(
        self,
        *,
        tenant_id: UUID,
        query: PurchaseOrderCorrectionSearchQuery,
    ) -> tuple[PurchaseOrderCorrectionSearchHit, ...]: ...


class PurchaseOrderMetadataCorrector(Protocol):
    def correct(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: CorrectPurchaseOrderMetadataRequest,
    ) -> CorrectPurchaseOrderMetadataResult: ...

    def soft_delete(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: SoftDeletePurchaseOrderRequest,
    ) -> CorrectPurchaseOrderMetadataResult: ...

    def restore(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: RestorePurchaseOrderRequest,
    ) -> CorrectPurchaseOrderMetadataResult: ...
