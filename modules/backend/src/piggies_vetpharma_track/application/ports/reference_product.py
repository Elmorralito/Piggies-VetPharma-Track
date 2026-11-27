"""Port for reference-product catalog (canonical product identity)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class ReferenceProductMedical:
    """Regulated / supervised attributes owned by the reference product.

    Full medical products populate withdrawal and storage. Supervised supplies
    only use ``requires_vfd`` and optional ``active_ingredient``.
    """

    requires_vfd: bool
    withdrawal_days: int | None = None
    storage_condition: str | None = None
    controlled_schedule: str | None = None
    active_ingredient: str | None = None


@dataclass(frozen=True, slots=True)
class ReferenceProductSnapshot:  # pylint: disable=too-many-instance-attributes
    """Reference product row for list/detail."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool
    presentation: str | None = None
    stage_applicability: str | None = None
    characteristics: str | None = None
    how_to_apply: str | None = None
    warnings: str | None = None
    bulk_density: Decimal | None = None
    medical: ReferenceProductMedical | None = None
    tags: tuple[str, ...] = ()
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CreateReferenceProductRequest:  # pylint: disable=too-many-instance-attributes
    """Create a canonical product (not a supplier SKU)."""

    code: str
    name: str
    item_class: str
    base_uom: str
    presentation: str | None = None
    stage_applicability: str | None = None
    characteristics: str | None = None
    how_to_apply: str | None = None
    warnings: str | None = None
    bulk_density: Decimal | None = None
    medical: ReferenceProductMedical | None = None
    tags: list[str] | None = None


@dataclass(frozen=True, slots=True)
class UpdateReferenceProductRequest:  # pylint: disable=too-many-instance-attributes
    """Partial update; code / item_class / base_uom stay immutable."""

    name: str | None = None
    presentation: str | None = None
    clear_presentation: bool = False
    stage_applicability: str | None = None
    clear_stage_applicability: bool = False
    characteristics: str | None = None
    clear_characteristics: bool = False
    how_to_apply: str | None = None
    clear_how_to_apply: bool = False
    warnings: str | None = None
    clear_warnings: bool = False
    bulk_density: Decimal | None = None
    clear_bulk_density: bool = False
    medical: ReferenceProductMedical | None = None
    is_active: bool | None = None
    tags: list[str] | None = None


class ReferenceProductRepository(Protocol):
    """Tenant-scoped reference product reads/writes."""

    def list_tags(
        self,
        *,
        tenant_id: UUID,
        q: str | None = None,
    ) -> tuple[str, ...]:
        """Return distinct normalized tags owned by ``tenant_id`` sorted alphabetically."""

    def list_products(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
        q: str | None = None,
        tag: str | None = None,
    ) -> PageResult[ReferenceProductSnapshot]:
        """Return one page of products ordered by (code, id)."""

    def get_product(
        self,
        *,
        tenant_id: UUID,
        product_id: UUID,
    ) -> ReferenceProductSnapshot:
        """Load one product; raise when missing."""

    def create_product(
        self,
        *,
        tenant_id: UUID,
        request: CreateReferenceProductRequest,
    ) -> ReferenceProductSnapshot:
        """Persist a new reference product."""

    def update_product(
        self,
        *,
        tenant_id: UUID,
        product_id: UUID,
        request: UpdateReferenceProductRequest,
    ) -> ReferenceProductSnapshot:
        """Update mutable fields; raise when missing."""

    def delete_product(
        self,
        *,
        tenant_id: UUID,
        product_id: UUID,
        replacement_product_id: UUID | None = None,
    ) -> None:
        """Hard-delete a product; optionally repoint dependents first."""
