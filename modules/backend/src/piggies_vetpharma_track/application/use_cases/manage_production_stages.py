"""Tenant-admin catalog of production stages."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.catalog.production_stage import (
    prepare_production_stage_code,
    prepare_production_stage_description,
    prepare_production_stage_name,
    prepare_production_stage_name_es,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin
from piggies_vetpharma_track.infrastructure.persistence.repositories.production_stage import (
    ProductionStageRecord,
    SqlAlchemyProductionStageRepository,
)


def _require_tenant_admin(grants: SiteRoleGrantRepository, context: AuthContext) -> None:
    live = grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
    assert_is_tenant_admin(live)


@dataclass(frozen=True, slots=True)
class ListProductionStagesCommand:
    """Active stages for forms, or every stage for the admin console."""

    active_only: bool = False


class ListProductionStagesHandler:
    """List production stages. Admin sees inactive rows; other callers see active only."""

    def __init__(
        self,
        *,
        repo: SqlAlchemyProductionStageRepository,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._repo = repo
        self._grants = grants

    def handle(
        self,
        context: AuthContext,
        command: ListProductionStagesCommand,
    ) -> tuple[ProductionStageRecord, ...]:
        """function handle."""
        if not command.active_only:
            _require_tenant_admin(self._grants, context)
        return self._repo.list_stages(tenant_id=context.tenant_id, active_only=command.active_only)


@dataclass(frozen=True, slots=True)
class CreateProductionStageCommand:
    """class CreateProductionStageCommand."""

    code: str
    name: str
    name_es: str | None = None
    description: str | None = None
    applies_to_all: bool = False


class CreateProductionStageHandler:
    """class CreateProductionStageHandler."""

    def __init__(
        self,
        *,
        repo: SqlAlchemyProductionStageRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._grants = grants
        self._uow = uow

    def handle(self, context: AuthContext, command: CreateProductionStageCommand) -> ProductionStageRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        try:
            record = self._repo.create_stage(
                tenant_id=context.tenant_id,
                code=prepare_production_stage_code(command.code),
                name=prepare_production_stage_name(command.name),
                name_es=prepare_production_stage_name_es(command.name_es),
                description=prepare_production_stage_description(command.description),
                applies_to_all=command.applies_to_all,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


@dataclass(frozen=True, slots=True)
class UpdateProductionStageCommand:  # pylint: disable=too-many-instance-attributes
    """class UpdateProductionStageCommand."""

    stage_id: UUID
    is_active: bool | None = None
    name: str | None = None
    name_es: str | None = None
    set_name_es: bool = False
    description: str | None = None
    set_description: bool = False
    applies_to_all: bool | None = None


class UpdateProductionStageHandler:
    """class UpdateProductionStageHandler."""

    def __init__(
        self,
        *,
        repo: SqlAlchemyProductionStageRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._grants = grants
        self._uow = uow

    def handle(self, context: AuthContext, command: UpdateProductionStageCommand) -> ProductionStageRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        name = prepare_production_stage_name(command.name) if command.name is not None else None
        name_es = prepare_production_stage_name_es(command.name_es) if command.set_name_es else None
        description = prepare_production_stage_description(command.description) if command.set_description else None
        try:
            record = self._repo.update_stage(
                tenant_id=context.tenant_id,
                stage_id=command.stage_id,
                is_active=command.is_active,
                name=name,
                name_es=name_es,
                set_name_es=command.set_name_es,
                description=description,
                set_description=command.set_description,
                applies_to_all=command.applies_to_all,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record
