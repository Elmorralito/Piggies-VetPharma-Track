"""Admin use cases for tenant UoM catalog + compatibility checks."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import CatalogQuery
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationSiteResolver
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.ports.uom_catalog import (
    CreateUomTypeRequest,
    CreateUomUnitRequest,
    UomCatalogRepository,
    UomTypeRecord,
    UomUnitRecord,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT
from piggies_vetpharma_track.domain.catalog.errors import (
    UomInactiveError,
    UomUnknownError,
)
from piggies_vetpharma_track.domain.catalog.uom import (
    assert_same_uom_type,
    prepare_uom_name,
    prepare_uom_name_es,
)
from piggies_vetpharma_track.domain.feed_mill import (
    MASS_TO_KG,
    VOLUME_TO_L,
    FeedWeightProfile,
    ResolvedWeight,
    quantize_weight,
    to_base_weight,
    validate_bin_entry_uom,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin


def _require_tenant_admin(grants: SiteRoleGrantRepository, context: AuthContext) -> None:
    live = grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
    assert_is_tenant_admin(live)


class UomCompatibilityService:
    """Resolve catalog units, enforce bin entry rules, and convert to item base UoM."""

    def __init__(
        self,
        *,
        catalog: UomCatalogRepository,
        items: CatalogQuery,
        bins: LocationSiteResolver | None = None,
    ) -> None:
        self._catalog = catalog
        self._items = items
        self._bins = bins

    def require_active_unit(self, *, tenant_id: UUID, code: str) -> UomUnitRecord:
        """function require_active_unit."""
        unit = self._catalog.get_unit_by_code(tenant_id=tenant_id, code=code)
        if unit is None:
            self._catalog.seed_defaults(tenant_id=tenant_id)
            unit = self._catalog.get_unit_by_code(tenant_id=tenant_id, code=code)
        if unit is None:
            raise UomUnknownError(details={"code": code})
        if not unit.is_active:
            raise UomInactiveError(details={"code": code})
        return unit

    def assert_base_uom(self, *, tenant_id: UUID, base_uom: str) -> UomUnitRecord:
        """function assert_base_uom."""
        return self.require_active_unit(tenant_id=tenant_id, code=base_uom)

    def assert_quantity_matches_item(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        quantity_uom: str,
    ) -> None:
        """function assert_quantity_matches_item."""
        item = self._items.get_item(tenant_id=tenant_id, item_id=item_id)
        base = self.require_active_unit(tenant_id=tenant_id, code=item.base_uom)
        quantity = self.require_active_unit(tenant_id=tenant_id, code=quantity_uom)
        assert_same_uom_type(
            base_uom=base.code,
            quantity_uom=quantity.code,
            base_type_id=base.type_id,
            quantity_type_id=quantity.type_id,
        )

    def resolve_for_bin(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        bin_id: UUID | None,
        quantity: Decimal,
        quantity_uom: str,
        operation: str,
    ) -> tuple[ResolvedWeight, bool]:
        """Validate bin entry rules and resolve ``(quantity, quantity_uom)`` to item ``base_uom``.

        Returns ``(resolved, is_feed_item)``.
        """
        item = self._items.get_item(tenant_id=tenant_id, item_id=item_id)
        base_unit = self.require_active_unit(tenant_id=tenant_id, code=item.base_uom)
        entered_unit = self.require_active_unit(tenant_id=tenant_id, code=quantity_uom)

        if bin_id is not None and self._bins is not None:
            bin_info = self._bins.resolve_bin_storage(tenant_id=tenant_id, bin_id=bin_id)
            if bin_info is not None:
                cap_type_code = (
                    self.require_active_unit(tenant_id=tenant_id, code=bin_info.capacity_uom).type_code
                    if bin_info.capacity_uom
                    else None
                )
                validate_bin_entry_uom(
                    storage_kind=bin_info.storage_kind,
                    capacity_uom=bin_info.capacity_uom,
                    capacity_uom_type_code=cap_type_code,
                    entered_uom=entered_unit.code,
                    entered_uom_type_code=entered_unit.type_code,
                    operation=operation,
                )

        conversions = self._catalog.list_conversion_factors(tenant_id=tenant_id, item_id=item_id)
        if item.item_class == ITEM_CLASS_FEED_INGREDIENT:
            profile = FeedWeightProfile(
                base_uom=item.base_uom,
                sack_weight=item.sack_weight,
                bulk_density=item.bulk_density,
            )
            return (
                to_base_weight(
                    quantity=quantity,
                    entered_uom=entered_unit.code,
                    profile=profile,
                    conversions=conversions,
                ),
                True,
            )

        if entered_unit.code == item.base_uom:
            return (
                ResolvedWeight(
                    base_quantity=quantize_weight(quantity),
                    base_uom=item.base_uom,
                    entered_quantity=quantize_weight(quantity),
                    entered_uom=entered_unit.code,
                    conversion_factor=Decimal("1.000000"),
                ),
                False,
            )

        if (entered_unit.code, item.base_uom) in conversions:
            factor = conversions[(entered_unit.code, item.base_uom)]
            return (
                ResolvedWeight(
                    base_quantity=quantize_weight(quantity * factor),
                    base_uom=item.base_uom,
                    entered_quantity=quantize_weight(quantity),
                    entered_uom=entered_unit.code,
                    conversion_factor=quantize_weight(factor),
                ),
                False,
            )

        if entered_unit.code in MASS_TO_KG and item.base_uom in MASS_TO_KG:
            factor = MASS_TO_KG[entered_unit.code] / MASS_TO_KG[item.base_uom]
            return (
                ResolvedWeight(
                    base_quantity=quantize_weight(quantity * factor),
                    base_uom=item.base_uom,
                    entered_quantity=quantize_weight(quantity),
                    entered_uom=entered_unit.code,
                    conversion_factor=quantize_weight(factor),
                ),
                False,
            )

        if entered_unit.code in VOLUME_TO_L and item.base_uom in VOLUME_TO_L:
            factor = VOLUME_TO_L[entered_unit.code] / VOLUME_TO_L[item.base_uom]
            return (
                ResolvedWeight(
                    base_quantity=quantize_weight(quantity * factor),
                    base_uom=item.base_uom,
                    entered_quantity=quantize_weight(quantity),
                    entered_uom=entered_unit.code,
                    conversion_factor=quantize_weight(factor),
                ),
                False,
            )

        assert_same_uom_type(
            base_uom=base_unit.code,
            quantity_uom=entered_unit.code,
            base_type_id=base_unit.type_id,
            quantity_type_id=entered_unit.type_id,
        )
        return (
            ResolvedWeight(
                base_quantity=quantize_weight(quantity),
                base_uom=entered_unit.code,
                entered_quantity=quantize_weight(quantity),
                entered_uom=entered_unit.code,
                conversion_factor=Decimal("1.000000"),
            ),
            False,
        )


@dataclass(frozen=True, slots=True)
class ListUomCatalogCommand:
    """class ListUomCatalogCommand."""

    include_inactive: bool = False


class ListUomCatalogHandler:
    """class ListUomCatalogHandler."""

    def __init__(
        self,
        *,
        catalog: UomCatalogRepository,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._catalog = catalog
        self._grants = grants

    def handle(
        self,
        context: AuthContext,
        command: ListUomCatalogCommand,
    ) -> tuple[tuple[UomTypeRecord, ...], tuple[UomUnitRecord, ...]]:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        types = self._catalog.list_types(
            tenant_id=context.tenant_id,
            include_inactive=command.include_inactive,
        )
        units = self._catalog.list_units(
            tenant_id=context.tenant_id,
            include_inactive=command.include_inactive,
        )
        return types, units


@dataclass(frozen=True, slots=True)
class CreateUomTypeCommand:
    """class CreateUomTypeCommand."""

    code: str
    name: str
    name_es: str | None = None


class CreateUomTypeHandler:
    """class CreateUomTypeHandler."""

    def __init__(
        self,
        *,
        catalog: UomCatalogRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._catalog = catalog
        self._grants = grants
        self._uow = uow

    def handle(self, context: AuthContext, command: CreateUomTypeCommand) -> UomTypeRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        try:
            record = self._catalog.create_type(
                tenant_id=context.tenant_id,
                request=CreateUomTypeRequest(
                    code=command.code.strip(),
                    name=prepare_uom_name(command.name),
                    name_es=prepare_uom_name_es(command.name_es),
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


@dataclass(frozen=True, slots=True)
class CreateUomUnitCommand:
    """class CreateUomUnitCommand."""

    type_id: UUID
    code: str
    name: str
    name_es: str | None = None


class CreateUomUnitHandler:
    """class CreateUomUnitHandler."""

    def __init__(
        self,
        *,
        catalog: UomCatalogRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._catalog = catalog
        self._grants = grants
        self._uow = uow

    def handle(self, context: AuthContext, command: CreateUomUnitCommand) -> UomUnitRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        try:
            record = self._catalog.create_unit(
                tenant_id=context.tenant_id,
                request=CreateUomUnitRequest(
                    type_id=command.type_id,
                    code=command.code.strip(),
                    name=prepare_uom_name(command.name),
                    name_es=prepare_uom_name_es(command.name_es),
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


@dataclass(frozen=True, slots=True)
class UpdateUomTypeCommand:
    """Patch active flag and/or bilingual display labels on a UoM type."""

    type_id: UUID
    is_active: bool | None = None
    name: str | None = None
    name_es: str | None = None
    set_name_es: bool = False


class UpdateUomTypeHandler:
    """class UpdateUomTypeHandler."""

    def __init__(
        self,
        *,
        catalog: UomCatalogRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._catalog = catalog
        self._grants = grants
        self._uow = uow

    def handle(self, context: AuthContext, command: UpdateUomTypeCommand) -> UomTypeRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        name = None if command.name is None else prepare_uom_name(command.name)
        name_es = prepare_uom_name_es(command.name_es) if command.set_name_es else None
        try:
            record = self._catalog.update_type(
                tenant_id=context.tenant_id,
                type_id=command.type_id,
                is_active=command.is_active,
                name=name,
                name_es=name_es,
                set_name_es=command.set_name_es,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


# Backward-compatible aliases used by older import sites / deps wiring.
SetUomTypeActiveCommand = UpdateUomTypeCommand
SetUomTypeActiveHandler = UpdateUomTypeHandler


@dataclass(frozen=True, slots=True)
class UpdateUomUnitCommand:
    """Patch active flag and/or bilingual display labels on a UoM unit."""

    unit_id: UUID
    is_active: bool | None = None
    name: str | None = None
    name_es: str | None = None
    set_name_es: bool = False


class UpdateUomUnitHandler:
    """class UpdateUomUnitHandler."""

    def __init__(
        self,
        *,
        catalog: UomCatalogRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._catalog = catalog
        self._grants = grants
        self._uow = uow

    def handle(self, context: AuthContext, command: UpdateUomUnitCommand) -> UomUnitRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        name = None if command.name is None else prepare_uom_name(command.name)
        name_es = prepare_uom_name_es(command.name_es) if command.set_name_es else None
        try:
            record = self._catalog.update_unit(
                tenant_id=context.tenant_id,
                unit_id=command.unit_id,
                is_active=command.is_active,
                name=name,
                name_es=name_es,
                set_name_es=command.set_name_es,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


SetUomUnitActiveCommand = UpdateUomUnitCommand
SetUomUnitActiveHandler = UpdateUomUnitHandler


@dataclass(frozen=True, slots=True)
class SeedUomDefaultsCommand:
    """Seed default UoM types/units for a tenant."""


class SeedUomDefaultsHandler:
    """class SeedUomDefaultsHandler."""

    def __init__(
        self,
        *,
        catalog: UomCatalogRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._catalog = catalog
        self._grants = grants
        self._uow = uow

    def handle(
        self,
        context: AuthContext,
        command: SeedUomDefaultsCommand,
    ) -> tuple[tuple[UomTypeRecord, ...], tuple[UomUnitRecord, ...]]:
        """function handle."""
        del command
        _require_tenant_admin(self._grants, context)
        try:
            self._catalog.seed_defaults(tenant_id=context.tenant_id)
            types = self._catalog.list_types(tenant_id=context.tenant_id, include_inactive=True)
            units = self._catalog.list_units(tenant_id=context.tenant_id, include_inactive=True)
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return types, units


class ListActiveUomUnitsHandler:
    """Any authenticated user may list active units for form selects."""

    def __init__(self, *, catalog: UomCatalogRepository, uow: UnitOfWork) -> None:
        self._catalog = catalog
        self._uow = uow

    def handle(self, *, tenant_id: UUID, type_id: UUID | None = None) -> tuple[UomUnitRecord, ...]:
        """Return active units, seeding standard defaults when the catalog is empty."""
        units = self._catalog.list_units(
            tenant_id=tenant_id,
            type_id=type_id,
            include_inactive=False,
        )
        if units or type_id is not None:
            return units
        if self._catalog.list_units(tenant_id=tenant_id, include_inactive=True):
            return units
        try:
            self._catalog.seed_defaults(tenant_id=tenant_id)
            self._uow.commit_durable()
            self._uow.rebind_tenant_rls(tenant_id)
        except Exception:
            self._uow.rollback()
            raise
        return self._catalog.list_units(
            tenant_id=tenant_id,
            type_id=type_id,
            include_inactive=False,
        )
