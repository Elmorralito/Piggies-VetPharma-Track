"""Create and list reference products (canonical catalog identity)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.reference_product import (
    CreateReferenceProductRequest,
    ReferenceProductMedical,
    ReferenceProductRepository,
    ReferenceProductSnapshot,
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
        )


@dataclass(frozen=True, slots=True)
class CreateReferenceProductCommand:
    """class CreateReferenceProductCommand."""

    code: str
    name: str
    item_class: str
    base_uom: str
    presentation: str | None = None
    stage_applicability: str | None = None
    medical: ReferenceProductMedical | None = None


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
                    medical=command.medical,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
