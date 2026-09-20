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
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.location.errors import LocationNotFoundError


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


class CreateSiteHandler:
    """Create a site; any authenticated tenant user may bootstrap the tree."""

    def __init__(self, *, writer: LocationWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateSiteCommand) -> SiteNode:
        """function handle."""
        try:
            result = self._writer.create_site(
                tenant_id=context.tenant_id,
                code=command.code,
                name=command.name,
                timezone=command.timezone,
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


class CreateBarnHandler:
    """Authorize ledger write at the site, then create a barn."""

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
        )
        try:
            result = self._writer.create_barn(
                tenant_id=context.tenant_id,
                site_id=command.site_id,
                code=command.code,
                name=command.name,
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


class CreatePenHandler:
    """Authorize ledger write at the barn's site, then create a pen."""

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

    def handle(self, *, context: AuthContext, command: CreatePenCommand) -> PenNode:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(barn_id=command.barn_id)),
        )
        try:
            result = self._writer.create_pen(
                tenant_id=context.tenant_id,
                barn_id=command.barn_id,
                code=command.code,
                name=command.name,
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


class CreateBinHandler:
    """Authorize ledger write at the pen's site, then create a bin."""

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

    def handle(self, *, context: AuthContext, command: CreateBinCommand) -> BinNode:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(pen_id=command.pen_id)),
        )
        try:
            result = self._writer.create_bin(
                tenant_id=context.tenant_id,
                pen_id=command.pen_id,
                code=command.code,
                name=command.name,
                capacity_quantity=command.capacity_quantity,
                capacity_uom=command.capacity_uom,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


class LocationKind(StrEnum):
    """Which hierarchy node to deactivate."""

    SITE = "site"
    BARN = "barn"
    PEN = "pen"
    BIN = "bin"


@dataclass(frozen=True, slots=True)
class DeactivateLocationCommand:
    """Application command: soft-deactivate one location node."""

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


def _scope_for(kind: LocationKind, location_id: UUID) -> LocationScopeRef:
    if kind is LocationKind.SITE:
        return LocationScopeRef(site_id=location_id)
    if kind is LocationKind.BARN:
        return LocationScopeRef(barn_id=location_id)
    if kind is LocationKind.PEN:
        return LocationScopeRef(pen_id=location_id)
    return LocationScopeRef(bin_id=location_id)
