"""Ports for minimum tenant bootstrap (roles + UoM catalog)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TenantBootstrapResult:
    """Outcome of idempotent minimum setup for one tenant."""

    tenant_id: UUID
    roles_created: tuple[str, ...]
    uom_types_ensured: int
    uom_units_ensured: int


class TenantBootstrapRepository(Protocol):
    """Ensure a tenant has the minimum catalog needed to operate."""

    def ensure_minimum_setup(self, *, tenant_id: UUID) -> TenantBootstrapResult:
        """Idempotently provision known roles and standard UoM types/units."""
