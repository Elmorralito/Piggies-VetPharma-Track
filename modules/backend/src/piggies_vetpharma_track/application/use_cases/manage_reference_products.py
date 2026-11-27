"""Create and list reference products (canonical catalog identity)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.reference_product import (
    CreateReferenceProductRequest,
    ReferenceProductMedical,
    ReferenceProductRepository,
    ReferenceProductSnapshot,
    UpdateReferenceProductRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import CATALOG_MANAGE


@dataclass(frozen=True, slots=True)
class ListReferenceProductsCommand:
    """class ListReferenceProductsCommand."""

    limit: int = 50
    cursor: str | None = None
    include_inactive: bool = False
    q: str | None = None
    tag: str | None = None


class ListReferenceProductsHandler:
    """class ListReferenceProductsHandler."""

    def __init__(self, *, repo: ReferenceProductRepository) -> None:
        self._repo = repo

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ListReferenceProductsCommand,
    ) -> PageResult[ReferenceProductSnapshot]:
        """function handle."""
        return self._repo.list_products(
            tenant_id=tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            include_inactive=command.include_inactive,
            q=command.q,
            tag=command.tag,
        )


@dataclass(frozen=True, slots=True)
class ListReferenceProductTagsCommand:
    """Query distinct normalized tags scoped to the caller tenant."""

    q: str | None = None


class ListReferenceProductTagsHandler:
    """Return sorted distinct tags across a tenant's reference products."""

    def __init__(self, *, repo: ReferenceProductRepository) -> None:
        self._repo = repo

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ListReferenceProductTagsCommand,
    ) -> tuple[str, ...]:
        """List distinct normalized tags for ``tenant_id``."""
        return self._repo.list_tags(tenant_id=tenant_id, q=command.q)


@dataclass(frozen=True, slots=True)
class CreateReferenceProductCommand:  # pylint: disable=too-many-instance-attributes
    """class CreateReferenceProductCommand."""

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


class CreateReferenceProductHandler:
    """class CreateReferenceProductHandler."""

    def __init__(
        self,
        *,
        repo: ReferenceProductRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uom: UomCompatibilityService,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uom = uom
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: CreateReferenceProductCommand,
    ) -> ReferenceProductSnapshot:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            CATALOG_MANAGE,
        )
        self._uom.assert_base_uom(tenant_id=context.tenant_id, base_uom=command.base_uom)
        try:
            result = self._repo.create_product(
                tenant_id=context.tenant_id,
                request=CreateReferenceProductRequest(
                    code=command.code,
                    name=command.name,
                    item_class=command.item_class,
                    base_uom=command.base_uom,
                    presentation=command.presentation,
                    stage_applicability=command.stage_applicability,
                    characteristics=command.characteristics,
                    how_to_apply=command.how_to_apply,
                    warnings=command.warnings,
                    bulk_density=command.bulk_density,
                    medical=command.medical,
                    tags=command.tags,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdateReferenceProductCommand:  # pylint: disable=too-many-instance-attributes
    """Partial update for an existing reference product."""

    product_id: UUID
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


class UpdateReferenceProductHandler:
    """Update mutable product fields; requires catalog.manage."""

    def __init__(
        self,
        *,
        repo: ReferenceProductRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: UpdateReferenceProductCommand,
    ) -> ReferenceProductSnapshot:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(context, CATALOG_MANAGE)
        try:
            result = self._repo.update_product(
                tenant_id=context.tenant_id,
                product_id=command.product_id,
                request=UpdateReferenceProductRequest(
                    name=command.name,
                    presentation=command.presentation,
                    clear_presentation=command.clear_presentation,
                    stage_applicability=command.stage_applicability,
                    clear_stage_applicability=command.clear_stage_applicability,
                    characteristics=command.characteristics,
                    clear_characteristics=command.clear_characteristics,
                    how_to_apply=command.how_to_apply,
                    clear_how_to_apply=command.clear_how_to_apply,
                    warnings=command.warnings,
                    clear_warnings=command.clear_warnings,
                    bulk_density=command.bulk_density,
                    clear_bulk_density=command.clear_bulk_density,
                    medical=command.medical,
                    is_active=command.is_active,
                    tags=command.tags,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class DeleteReferenceProductCommand:
    """Hard-delete one reference product; optional replacement for dependents."""

    product_id: UUID
    replacement_product_id: UUID | None = None


class DeleteReferenceProductHandler:
    """Hard-delete a reference product, optionally repointing dependents first."""

    def __init__(
        self,
        *,
        repo: ReferenceProductRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: DeleteReferenceProductCommand,
    ) -> None:
        """Require catalog.manage, then delete (with optional repoint)."""
        self._authorizer.assert_any_site_ledger_write(context, CATALOG_MANAGE)
        try:
            self._repo.delete_product(
                tenant_id=context.tenant_id,
                product_id=command.product_id,
                replacement_product_id=command.replacement_product_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
