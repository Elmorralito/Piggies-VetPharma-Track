"""Port for tenant UoM type/unit catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class UomTypeRecord:
    """Persisted UoM type row."""

    id: UUID
    code: str
    name: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class UomUnitRecord:
    """Persisted UoM unit row with parent type code."""

    id: UUID
    type_id: UUID
    code: str
    name: str
    is_active: bool
    type_code: str


@dataclass(frozen=True, slots=True)
class CreateUomTypeRequest:
    """Create a UoM type."""

    code: str
    name: str


@dataclass(frozen=True, slots=True)
class CreateUomUnitRequest:
    """Create a UoM unit under a type."""

    type_id: UUID
    code: str
    name: str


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

    def set_type_active(self, *, tenant_id: UUID, type_id: UUID, is_active: bool) -> UomTypeRecord:
        """Activate or deactivate a UoM type."""

    def set_unit_active(self, *, tenant_id: UUID, unit_id: UUID, is_active: bool) -> UomUnitRecord:
        """Activate or deactivate a UoM unit."""

    def seed_defaults(self, *, tenant_id: UUID) -> tuple[UomTypeRecord, ...]:
        """Insert standard types/units if missing; idempotent per code."""
