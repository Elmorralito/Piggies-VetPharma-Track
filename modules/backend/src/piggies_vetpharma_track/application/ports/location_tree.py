"""Port: location hierarchy tree reads and writes (FR-1.3)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class BinNode:
    """Bin summary (leaf of the location tree)."""

    id: UUID
    code: str
    name: str
    capacity_quantity: Decimal | None
    capacity_uom: str | None
    is_active: bool


@dataclass(frozen=True, slots=True)
class PenNode:
    """Pen summary with nested bins."""

    id: UUID
    code: str
    name: str
    is_active: bool
    bins: tuple[BinNode, ...] = ()


@dataclass(frozen=True, slots=True)
class BarnNode:
    """Barn summary with nested pens."""

    id: UUID
    code: str
    name: str
    is_active: bool
    pens: tuple[PenNode, ...] = ()


@dataclass(frozen=True, slots=True)
class SiteNode:
    """Site summary with nested barns."""

    id: UUID
    code: str
    name: str
    timezone: str
    is_active: bool
    country_code: str | None = None
    barns: tuple[BarnNode, ...] = ()


@dataclass(frozen=True, slots=True)
class LocationTreeResult:
    """Full tenant location tree."""

    sites: tuple[SiteNode, ...]


class LocationTreeQuery(Protocol):
    """Tenant-scoped nested location reads."""

    def get_tree(
        self,
        *,
        tenant_id: UUID,
        include_inactive: bool = False,
    ) -> LocationTreeResult:
        """Return sites → barns → pens → bins nested in memory."""


class LocationWriter(Protocol):
    """Persist location hierarchy changes; caller commits the Unit of Work."""

    def create_site(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        timezone: str = "UTC",
        country_code: str | None = None,
        created_by_user_id: UUID | None = None,
    ) -> SiteNode:
        """Create a site under the tenant."""

    def create_barn(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        code: str,
        name: str,
        created_by_user_id: UUID | None = None,
    ) -> BarnNode:
        """Create a barn under a site."""

    def create_pen(
        self,
        *,
        tenant_id: UUID,
        barn_id: UUID,
        code: str,
        name: str,
        created_by_user_id: UUID | None = None,
    ) -> PenNode:
        """Create a pen under a barn."""

    def create_bin(
        self,
        *,
        tenant_id: UUID,
        pen_id: UUID,
        code: str,
        name: str,
        capacity_quantity: Decimal | None = None,
        capacity_uom: str | None = None,
        created_by_user_id: UUID | None = None,
    ) -> BinNode:
        """Create a bin under a pen."""

    def ensure_barn_default_storage(self, *, tenant_id: UUID, barn_id: UUID) -> BarnNode:
        """Ensure the barn has an active ``_DEFAULT`` pen + bin for stock ops."""

    def deactivate_site(self, *, tenant_id: UUID, site_id: UUID) -> SiteNode:
        """Soft-deactivate a site and cascade to barns (and their pens/bins)."""

    def deactivate_barn(self, *, tenant_id: UUID, barn_id: UUID) -> BarnNode:
        """Soft-deactivate a barn and cascade to pens/bins."""

    def deactivate_pen(self, *, tenant_id: UUID, pen_id: UUID) -> PenNode:
        """Soft-deactivate a pen and cascade to bins."""

    def deactivate_bin(self, *, tenant_id: UUID, bin_id: UUID) -> BinNode:
        """Soft-deactivate a bin."""

    def activate_site(self, *, tenant_id: UUID, site_id: UUID) -> SiteNode:
        """Soft-reactivate a site (children stay inactive until activated)."""

    def activate_barn(self, *, tenant_id: UUID, barn_id: UUID) -> BarnNode:
        """Soft-reactivate a barn and restore auto-managed default storage if present."""

    def activate_pen(self, *, tenant_id: UUID, pen_id: UUID) -> PenNode:
        """Soft-reactivate a pen and restore auto-managed default bin if present."""

    def activate_bin(self, *, tenant_id: UUID, bin_id: UUID) -> BinNode:
        """Soft-reactivate a bin."""
