"""Port for reference-product catalog (canonical product identity)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class ReferenceProductMedical:
    """Medical attributes owned by the reference product."""

    requires_vfd: bool
    withdrawal_days: int
    storage_condition: str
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
    medical: ReferenceProductMedical | None = None


@dataclass(frozen=True, slots=True)
class CreateReferenceProductRequest:
    """Create a canonical product (not a supplier SKU)."""

    code: str
    name: str
    item_class: str
    base_uom: str
    presentation: str | None = None
    stage_applicability: str | None = None
    medical: ReferenceProductMedical | None = None


class ReferenceProductRepository(Protocol):
    """Tenant-scoped reference product reads/writes."""

    def list_products(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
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
