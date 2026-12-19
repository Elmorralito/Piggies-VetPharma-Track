"""Port for inventory catalog reads and writes (FR-2.1–2.4 / FR-9.3)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.reference_product import (
    CreateReferenceProductRequest,
    ReferenceProductSnapshot,
)


@dataclass(frozen=True, slots=True)
class InventoryItemSummary:
    """One catalog row for list responses."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool
    presentation: str | None = None
    stage_applicability: str | None = None
    supplier_sku: str | None = None
    supplier_id: UUID | None = None
    unit_price: Decimal | None = None
    currency: str | None = None
    iva_percent: Decimal | None = None
    reference_product_id: UUID | None = None
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    tags: tuple[str, ...] = ()
    created_at: datetime | None = None
    updated_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None


@dataclass(frozen=True, slots=True)
class MedicalProductAttributes:
    """Regulated medical subtype fields."""

    requires_vfd: bool
    withdrawal_days: int
    storage_condition: str
    controlled_schedule: str | None = None
    active_ingredient: str | None = None


# pylint: disable-next=too-many-instance-attributes
@dataclass(frozen=True, slots=True)
class InventoryItemDetail:
    """Catalog item with optional medical / feed subtype payload."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool
    medical: MedicalProductAttributes | None = None
    is_feed_ingredient: bool = False
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    presentation: str | None = None
    stage_applicability: str | None = None
    supplier_sku: str | None = None
    supplier_id: UUID | None = None
    unit_price: Decimal | None = None
    currency: str | None = None
    iva_percent: Decimal | None = None
    reference_product_id: UUID | None = None
    tags: tuple[str, ...] = ()
    created_at: datetime | None = None
    updated_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None


@dataclass(frozen=True, slots=True)
class CreateInventoryItemRequest:
    """Create a stockable item linked to a reference product (supplier offer)."""

    reference_product_id: UUID
    code: str | None = None
    name: str | None = None
    presentation: str | None = None
    supplier_sku: str | None = None
    supplier_id: UUID | None = None
    unit_price: Decimal | None = None
    currency: str | None = None
    sack_weight: Decimal | None = None
    iva_percent: Decimal | None = None
    created_by_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class UpdateInventoryItemRequest:
    """Update mutable attributes on an inventory item (including feed sack weight)."""

    name: str | None = None
    presentation: str | None = None
    clear_presentation: bool = False
    supplier_sku: str | None = None
    clear_supplier_sku: bool = False
    unit_price: Decimal | None = None
    currency: str | None = None
    clear_price: bool = False
    iva_percent: Decimal | None = None
    clear_iva_percent: bool = False
    sack_weight: Decimal | None = None
    clear_sack_weight: bool = False
    is_active: bool | None = None


class CatalogQuery(Protocol):
    """Tenant-scoped catalog reads with opaque cursor pagination."""

    def list_items(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
        q: str | None = None,
        tag: str | None = None,
    ) -> PageResult[InventoryItemSummary]:
        """Return one page of items ordered by (code, id)."""

    def get_item(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
    ) -> InventoryItemDetail:
        """Load one item with subtype fields; raise when missing."""


class CatalogWriter(Protocol):
    """Persist catalog creates and unused-item deletes; caller commits UoW."""

    def create_item(
        self,
        *,
        tenant_id: UUID,
        request: CreateInventoryItemRequest,
    ) -> InventoryItemDetail:
        """Insert inventory_item (+ subtype) and return the detail view."""

    def update_item(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        request: UpdateInventoryItemRequest,
    ) -> InventoryItemDetail:
        """Update mutable item fields (name, price, supplier SKU, sack_weight)."""

    def delete_item(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        replacement_item_id: UUID | None = None,
    ) -> None:
        """Hard-delete an item; optionally repoint dependents first."""


class ReceiptCatalogPort(CatalogWriter, Protocol):
    """Catalog lookups and product creation needed by receipt provisioning and PO confirm."""

    def list_active_product_names(self, *, tenant_id: UUID) -> list[tuple[UUID, str]]:
        """Id and name of every active reference product, for near-duplicate checks."""

    def find_active_product_by_exact_name(
        self,
        *,
        tenant_id: UUID,
        name: str,
    ) -> ReferenceProductSnapshot | None:
        """Active reference product with the same trimmed name (case-insensitive)."""

    def find_active_product_named_in(
        self,
        *,
        tenant_id: UUID,
        text: str,
    ) -> ReferenceProductSnapshot | None:
        """Longest active product name that appears inside ``text`` (case-insensitive)."""

    def find_active_supplier_item_for_product(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        reference_product_id: UUID,
    ) -> InventoryItemDetail | None:
        """Active supplier SKU for one reference product, if any."""

    def get_product(self, *, tenant_id: UUID, product_id: UUID) -> ReferenceProductSnapshot:
        """Load one reference product; raise when missing."""

    def create_product(
        self,
        *,
        tenant_id: UUID,
        request: CreateReferenceProductRequest,
    ) -> ReferenceProductSnapshot:
        """Insert a new reference product and return its snapshot."""
