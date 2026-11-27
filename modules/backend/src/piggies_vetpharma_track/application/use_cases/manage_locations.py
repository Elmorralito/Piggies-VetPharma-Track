"""Manage location hierarchy tree and writes (FR-1.3)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.location_tree import (
    BarnNode,
    BinNode,
    LocationTreeQuery,
    LocationTreeResult,
    LocationWriter,
    PenNode,
    SiteNode,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import LOCATIONS_MANAGE
from piggies_vetpharma_track.domain.location.errors import (
    DEFAULT_BIN_CODE,
    DEFAULT_PEN_CODE,
    LocationNotFoundError,
    PenBinHierarchyDisabledError,
)
from piggies_vetpharma_track.reference import require_country, require_timezone


@dataclass(frozen=True, slots=True)
class GetLocationTreeCommand:
    """Application command: load the tenant location tree."""

    include_inactive: bool = False


class GetLocationTreeHandler:
    """Return the nested location tree for an authenticated tenant."""

    def __init__(self, *, query: LocationTreeQuery) -> None:
        self._query = query

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: GetLocationTreeCommand,
    ) -> LocationTreeResult:
        """function handle."""
        return self._query.get_tree(
            tenant_id=tenant_id,
            include_inactive=command.include_inactive,
        )


@dataclass(frozen=True, slots=True)
class CreateSiteCommand:
    """Application command: create a site."""

    code: str
    name: str
    timezone: str = "UTC"
    country_code: str | None = None
    production_stage_id: UUID | None = None
    feed_storage_mode: str = "both"


class CreateSiteHandler:
    """Create a site. Initial empty-tenant bootstrap is allowed; subsequent sites require locations.manage."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        uow: UnitOfWork,
        tree_query: LocationTreeQuery | None = None,
        authorizer: AuthorizeSiteScopedActionHandler | None = None,
    ) -> None:
        self._writer = writer
        self._uow = uow
        self._tree_query = tree_query
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: CreateSiteCommand) -> SiteNode:
        """function handle."""
        if self._authorizer is not None and self._tree_query is not None:
            existing = self._tree_query.get_tree(tenant_id=context.tenant_id, include_inactive=True)
            if existing.sites:
                self._authorizer.assert_any_site_ledger_write(context, LOCATIONS_MANAGE)
        timezone = require_timezone(command.timezone)
        country_code = require_country(command.country_code) if command.country_code else None
        try:
            result = self._writer.create_site(
                tenant_id=context.tenant_id,
                code=command.code,
                name=command.name,
                timezone=timezone,
                country_code=country_code,
                created_by_user_id=context.user_id,
                production_stage_id=command.production_stage_id,
                feed_storage_mode=command.feed_storage_mode,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class CreateBarnCommand:
    """Application command: create a barn under a site."""

    site_id: UUID
    code: str
    name: str
    production_stage_id: UUID | None = None
    feed_storage_mode: str | None = None


class CreateBarnHandler:
    """Authorize ledger write at the site, then create a barn with default storage.

    Always provisions a default pen + bin so barn-only working location can
    resolve to a stockable bin (advanced pen/bin UI may hide these defaults).
    """

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateBarnCommand) -> BarnNode:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=command.site_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.create_barn(
                tenant_id=context.tenant_id,
                site_id=command.site_id,
                code=command.code,
                name=command.name,
                created_by_user_id=context.user_id,
                production_stage_id=command.production_stage_id,
                feed_storage_mode=command.feed_storage_mode,
            )
            # Always provision barn-level default storage so barn-only working
            # location can resolve to a stockable bin (pen/bin UI may hide these).
            pen = self._writer.create_pen(
                tenant_id=context.tenant_id,
                barn_id=result.id,
                code=DEFAULT_PEN_CODE,
                name=command.name,
                created_by_user_id=context.user_id,
            )
            self._writer.create_bin(
                tenant_id=context.tenant_id,
                pen_id=pen.id,
                code=DEFAULT_BIN_CODE,
                name=command.name,
                created_by_user_id=context.user_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class CreatePenCommand:
    """Application command: create a pen under a barn."""

    barn_id: UUID
    code: str
    name: str
    production_stage_id: UUID | None = None


class CreatePenHandler:
    """Authorize ledger write at the barn's site, then create a pen."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        settings: TenantSettingsRepository,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._settings = settings
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreatePenCommand) -> PenNode:
        """function handle."""
        if not self._settings.get(tenant_id=context.tenant_id).pen_bin_hierarchy_enabled:
            raise PenBinHierarchyDisabledError()
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(barn_id=command.barn_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.create_pen(
                tenant_id=context.tenant_id,
                barn_id=command.barn_id,
                code=command.code,
                name=command.name,
                created_by_user_id=context.user_id,
                production_stage_id=command.production_stage_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class CreateBinCommand:
    """Application command: create a bin under a pen."""

    pen_id: UUID
    code: str
    name: str
    capacity_quantity: Decimal | None = None
    capacity_uom: str | None = None
    production_stage_id: UUID | None = None
    storage_kind: str = "general"


class CreateBinHandler:
    """Authorize ledger write at the pen's site, then create a bin."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        settings: TenantSettingsRepository,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._settings = settings
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateBinCommand) -> BinNode:
        """function handle."""
        if not self._settings.get(tenant_id=context.tenant_id).pen_bin_hierarchy_enabled:
            raise PenBinHierarchyDisabledError()
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(pen_id=command.pen_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.create_bin(
                tenant_id=context.tenant_id,
                pen_id=command.pen_id,
                code=command.code,
                name=command.name,
                capacity_quantity=command.capacity_quantity,
                capacity_uom=command.capacity_uom,
                created_by_user_id=context.user_id,
                production_stage_id=command.production_stage_id,
                storage_kind=command.storage_kind,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class EnsureBarnDefaultStorageCommand:
    """Ensure barn has resolvable default stock storage."""

    barn_id: UUID


class EnsureBarnDefaultStorageHandler:
    """Create/reactivate ``_DEFAULT`` pen+bin under a barn for barn-only selection."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: EnsureBarnDefaultStorageCommand,
    ) -> BarnNode:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(barn_id=command.barn_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.ensure_barn_default_storage(
                tenant_id=context.tenant_id,
                barn_id=command.barn_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


class LocationKind(StrEnum):
    """Which hierarchy node to deactivate or activate."""

    SITE = "site"
    BARN = "barn"
    PEN = "pen"
    BIN = "bin"


@dataclass(frozen=True, slots=True)
class DeactivateLocationCommand:
    """Application command: soft-deactivate one location node (cascades downward)."""

    kind: LocationKind
    location_id: UUID


class DeactivateLocationHandler:
    """Authorize ledger write at the owning site, then soft-deactivate the node."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: DeactivateLocationCommand,
    ) -> SiteNode | BarnNode | PenNode | BinNode:
        """function handle."""
        location = _scope_for(command.kind, command.location_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=location),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._deactivate(tenant_id=context.tenant_id, command=command)
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result

    def _deactivate(
        self,
        *,
        tenant_id: UUID,
        command: DeactivateLocationCommand,
    ) -> SiteNode | BarnNode | PenNode | BinNode:
        if command.kind is LocationKind.SITE:
            return self._writer.deactivate_site(tenant_id=tenant_id, site_id=command.location_id)
        if command.kind is LocationKind.BARN:
            return self._writer.deactivate_barn(tenant_id=tenant_id, barn_id=command.location_id)
        if command.kind is LocationKind.PEN:
            return self._writer.deactivate_pen(tenant_id=tenant_id, pen_id=command.location_id)
        if command.kind is LocationKind.BIN:
            return self._writer.deactivate_bin(tenant_id=tenant_id, bin_id=command.location_id)
        raise LocationNotFoundError(
            details={"kind": str(command.kind), "location_id": str(command.location_id)},
        )


@dataclass(frozen=True, slots=True)
class ActivateLocationCommand:
    """Application command: soft-reactivate one location node (no cascade)."""

    kind: LocationKind
    location_id: UUID


class ActivateLocationHandler:
    """Authorize ledger write at the owning site, then soft-reactivate the node."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: ActivateLocationCommand,
    ) -> SiteNode | BarnNode | PenNode | BinNode:
        """function handle."""
        location = _scope_for(command.kind, command.location_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=location),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._activate(tenant_id=context.tenant_id, command=command)
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result

    def _activate(
        self,
        *,
        tenant_id: UUID,
        command: ActivateLocationCommand,
    ) -> SiteNode | BarnNode | PenNode | BinNode:
        if command.kind is LocationKind.SITE:
            return self._writer.activate_site(tenant_id=tenant_id, site_id=command.location_id)
        if command.kind is LocationKind.BARN:
            return self._writer.activate_barn(tenant_id=tenant_id, barn_id=command.location_id)
        if command.kind is LocationKind.PEN:
            return self._writer.activate_pen(tenant_id=tenant_id, pen_id=command.location_id)
        if command.kind is LocationKind.BIN:
            return self._writer.activate_bin(tenant_id=tenant_id, bin_id=command.location_id)
        raise LocationNotFoundError(
            details={"kind": str(command.kind), "location_id": str(command.location_id)},
        )


def _scope_for(kind: LocationKind, location_id: UUID) -> LocationScopeRef:
    if kind is LocationKind.SITE:
        return LocationScopeRef(site_id=location_id)
    if kind is LocationKind.BARN:
        return LocationScopeRef(barn_id=location_id)
    if kind is LocationKind.PEN:
        return LocationScopeRef(pen_id=location_id)
    return LocationScopeRef(bin_id=location_id)


@dataclass(frozen=True, slots=True)
class UpdateSiteCommand:  # pylint: disable=too-many-instance-attributes
    """Application command: update site identity and locale."""

    site_id: UUID
    code: str
    name: str
    timezone: str
    country_code: str | None = None
    production_stage_id: UUID | None = None
    set_production_stage: bool = False
    feed_storage_mode: str | None = None


class UpdateSiteHandler:
    """Authorize LOCATIONS_MANAGE at the site, then update fields."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: UpdateSiteCommand) -> SiteNode:
        """function handle."""
        timezone = require_timezone(command.timezone)
        country_code = require_country(command.country_code) if command.country_code else None
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=command.site_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.update_site(
                tenant_id=context.tenant_id,
                site_id=command.site_id,
                code=command.code,
                name=command.name,
                timezone=timezone,
                country_code=country_code,
                production_stage_id=command.production_stage_id,
                set_production_stage=command.set_production_stage,
                feed_storage_mode=command.feed_storage_mode,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdateBarnCommand:
    """Application command: update barn code/name and optional production stage."""

    barn_id: UUID
    code: str
    name: str
    production_stage_id: UUID | None = None
    set_production_stage: bool = False
    feed_storage_mode: str | None = None
    set_feed_storage_mode: bool = False


class UpdateBarnHandler:
    """Authorize LOCATIONS_MANAGE at the barn's site, then update."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: UpdateBarnCommand) -> BarnNode:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(barn_id=command.barn_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.update_barn(
                tenant_id=context.tenant_id,
                barn_id=command.barn_id,
                code=command.code,
                name=command.name,
                production_stage_id=command.production_stage_id,
                set_production_stage=command.set_production_stage,
                feed_storage_mode=command.feed_storage_mode,
                set_feed_storage_mode=command.set_feed_storage_mode,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdatePenCommand:
    """Application command: update pen code/name and optional production stage."""

    pen_id: UUID
    code: str
    name: str
    production_stage_id: UUID | None = None
    set_production_stage: bool = False


class UpdatePenHandler:
    """Authorize LOCATIONS_MANAGE at the pen's site, then update."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        settings: TenantSettingsRepository,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._settings = settings
        self._uow = uow

    def handle(self, *, context: AuthContext, command: UpdatePenCommand) -> PenNode:
        """function handle."""
        if not self._settings.get(tenant_id=context.tenant_id).pen_bin_hierarchy_enabled:
            raise PenBinHierarchyDisabledError()
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(pen_id=command.pen_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.update_pen(
                tenant_id=context.tenant_id,
                pen_id=command.pen_id,
                code=command.code,
                name=command.name,
                production_stage_id=command.production_stage_id,
                set_production_stage=command.set_production_stage,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdateBinCommand:  # pylint: disable=too-many-instance-attributes
    """Application command: update bin identity, capacity, and optional stage."""

    bin_id: UUID
    code: str
    name: str
    capacity_quantity: Decimal | None = None
    capacity_uom: str | None = None
    production_stage_id: UUID | None = None
    set_production_stage: bool = False
    storage_kind: str | None = None


class UpdateBinHandler:
    """Authorize LOCATIONS_MANAGE at the bin's site, then update."""

    def __init__(
        self,
        *,
        writer: LocationWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        settings: TenantSettingsRepository,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._settings = settings
        self._uow = uow

    def handle(self, *, context: AuthContext, command: UpdateBinCommand) -> BinNode:
        """function handle."""
        if not self._settings.get(tenant_id=context.tenant_id).pen_bin_hierarchy_enabled:
            raise PenBinHierarchyDisabledError()
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
            LOCATIONS_MANAGE,
        )
        try:
            result = self._writer.update_bin(
                tenant_id=context.tenant_id,
                bin_id=command.bin_id,
                code=command.code,
                name=command.name,
                capacity_quantity=command.capacity_quantity,
                production_stage_id=command.production_stage_id,
                set_production_stage=command.set_production_stage,
                capacity_uom=command.capacity_uom,
                storage_kind=command.storage_kind,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
