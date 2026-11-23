"""Port: location hierarchy tree reads and writes (FR-1.3)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class StageFields:
    """Own override plus effective stage after walking parents.

    ``production_stage_id`` null means inherit. Effective fields are the resolved
    stage for display and consume; ``production_stage_inherited`` is true when
    the effective stage came from a parent.
    """

    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


@dataclass(frozen=True, slots=True)
class BinNode:
    """Bin summary (leaf of the location tree)."""

    id: UUID
    code: str
    name: str
    capacity_quantity: Decimal | None
    capacity_uom: str | None
    is_active: bool
    storage_kind: str = "general"
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


@dataclass(frozen=True, slots=True)
class PenNode:
    """Pen summary with nested bins."""

    id: UUID
    code: str
    name: str
    is_active: bool
    bins: tuple[BinNode, ...] = ()
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


@dataclass(frozen=True, slots=True)
class BarnNode:
    """Barn summary with nested pens."""

    id: UUID
    code: str
    name: str
    is_active: bool
    pens: tuple[PenNode, ...] = ()
    feed_storage_mode: str | None = None
    feed_storage_mode_inherited: bool = True
    effective_feed_storage_mode: str = "both"
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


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
    feed_storage_mode: str = "both"
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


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
        production_stage_id: UUID | None = None,
        feed_storage_mode: str = "both",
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
        production_stage_id: UUID | None = None,
        feed_storage_mode: str | None = None,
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
        production_stage_id: UUID | None = None,
    ) -> PenNode:
        """Create a pen under a barn."""

    def create_bin(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        pen_id: UUID,
        code: str,
        name: str,
        capacity_quantity: Decimal | None = None,
        capacity_uom: str | None = None,
        created_by_user_id: UUID | None = None,
        production_stage_id: UUID | None = None,
        storage_kind: str = "general",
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

    def update_site(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        code: str,
        name: str,
        timezone: str,
        country_code: str | None,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
        feed_storage_mode: str | None = None,
    ) -> SiteNode:
        """Update site identity, locale, and optional production stage / feed storage mode."""

    def update_barn(
        self,
        *,
        tenant_id: UUID,
        barn_id: UUID,
        code: str,
        name: str,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
        feed_storage_mode: str | None = None,
        set_feed_storage_mode: bool = False,
    ) -> BarnNode:
        """Update barn code/name and optional production stage / feed storage mode."""

    def update_pen(
        self,
        *,
        tenant_id: UUID,
        pen_id: UUID,
        code: str,
        name: str,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
    ) -> PenNode:
        """Update pen code/name and optional production stage."""

    def update_bin(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID,
        code: str,
        name: str,
        capacity_quantity: Decimal | None = None,
        capacity_uom: str | None = None,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
        storage_kind: str | None = None,
    ) -> BinNode:
        """Update bin identity, capacity, and optional production stage."""
