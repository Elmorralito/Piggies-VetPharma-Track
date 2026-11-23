"""Port for tenant UoM type/unit catalog."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class UomTypeRecord:
    """Persisted UoM type row."""

    id: UUID
    code: str
    name: str
    is_active: bool
    name_es: str | None = None


@dataclass(frozen=True, slots=True)
class UomUnitRecord:
    """Persisted UoM unit row with parent type code."""

    id: UUID
    type_id: UUID
    code: str
    name: str
    is_active: bool
    type_code: str
    name_es: str | None = None


@dataclass(frozen=True, slots=True)
class CreateUomTypeRequest:
    """Create a UoM type."""

    code: str
    name: str
    name_es: str | None = None


@dataclass(frozen=True, slots=True)
class CreateUomUnitRequest:
    """Create a UoM unit under a type."""

    type_id: UUID
    code: str
    name: str
    name_es: str | None = None


class UomCatalogRepository(Protocol):
    """Tenant-scoped unit type and unit master data."""

    def list_types(self, *, tenant_id: UUID, include_inactive: bool = False) -> tuple[UomTypeRecord, ...]:
        """List UoM types for the tenant."""

    def list_units(
        self,
        *,
        tenant_id: UUID,
        type_id: UUID | None = None,
        include_inactive: bool = False,
    ) -> tuple[UomUnitRecord, ...]:
        """List UoM units, optionally filtered by type."""

    def get_unit_by_code(self, *, tenant_id: UUID, code: str) -> UomUnitRecord | None:
        """Return a unit by code, or None."""

    def create_type(self, *, tenant_id: UUID, request: CreateUomTypeRequest) -> UomTypeRecord:
        """Insert a UoM type."""

    def create_unit(self, *, tenant_id: UUID, request: CreateUomUnitRequest) -> UomUnitRecord:
        """Insert a UoM unit."""

    def update_type(
        self,
        *,
        tenant_id: UUID,
        type_id: UUID,
        is_active: bool | None = None,
        name: str | None = None,
        name_es: str | None = None,
        set_name_es: bool = False,
    ) -> UomTypeRecord:
        """Patch active flag and/or bilingual labels on a UoM type."""

    def update_unit(
        self,
        *,
        tenant_id: UUID,
        unit_id: UUID,
        is_active: bool | None = None,
        name: str | None = None,
        name_es: str | None = None,
        set_name_es: bool = False,
    ) -> UomUnitRecord:
        """Patch active flag and/or bilingual labels on a UoM unit."""

    def seed_defaults(self, *, tenant_id: UUID) -> tuple[UomTypeRecord, ...]:
        """Insert standard types/units if missing; idempotent per code."""

    def list_conversion_factors(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
    ) -> dict[tuple[str, str], Decimal]:
        """Return directional (from_uom, to_uom) → factor map; item overrides win."""
