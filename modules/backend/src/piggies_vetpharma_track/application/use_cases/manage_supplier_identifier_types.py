"""Tenant-admin catalog of supplier identification-number types."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.procurement import (
    ProcurementRepository,
    SupplierIdentifierTypeRecord,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin
from piggies_vetpharma_track.domain.procurement.identifier_type import (
    prepare_identifier_data_type,
    prepare_identifier_type_code,
    prepare_identifier_type_name,
    prepare_identifier_type_name_es,
)


def _require_tenant_admin(grants: SiteRoleGrantRepository, context: AuthContext) -> None:
    live = grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
    assert_is_tenant_admin(live)


@dataclass(frozen=True, slots=True)
class ListSupplierIdentifierTypesCommand:
    """class ListSupplierIdentifierTypesCommand."""


class ListSupplierIdentifierTypesHandler:
    """List identification types for the admin console."""

    def __init__(self, *, repo: ProcurementRepository, grants: SiteRoleGrantRepository) -> None:
        self._repo = repo
        self._grants = grants

    def handle(
        self,
        context: AuthContext,
        command: ListSupplierIdentifierTypesCommand,
    ) -> tuple[SupplierIdentifierTypeRecord, ...]:
        """function handle."""
        del command
        _require_tenant_admin(self._grants, context)
        return self._repo.list_supplier_identifier_types(tenant_id=context.tenant_id)


@dataclass(frozen=True, slots=True)
class CreateSupplierIdentifierTypeCommand:
    """class CreateSupplierIdentifierTypeCommand."""

    code: str
    name: str
    data_type: str | None = None
    name_es: str | None = None


class CreateSupplierIdentifierTypeHandler:
    """class CreateSupplierIdentifierTypeHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._grants = grants
        self._uow = uow

    def handle(
        self,
        context: AuthContext,
        command: CreateSupplierIdentifierTypeCommand,
    ) -> SupplierIdentifierTypeRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        try:
            record = self._repo.create_supplier_identifier_type(
                tenant_id=context.tenant_id,
                code=prepare_identifier_type_code(command.code),
                name=prepare_identifier_type_name(command.name),
                data_type=prepare_identifier_data_type(command.data_type),
                name_es=prepare_identifier_type_name_es(command.name_es),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record


@dataclass(frozen=True, slots=True)
class UpdateSupplierIdentifierTypeCommand:
    """Patch active flag and/or bilingual display labels."""

    type_id: UUID
    is_active: bool | None = None
    name: str | None = None
    name_es: str | None = None
    set_name_es: bool = False


class UpdateSupplierIdentifierTypeHandler:
    """class UpdateSupplierIdentifierTypeHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._grants = grants
        self._uow = uow

    def handle(
        self,
        context: AuthContext,
        command: UpdateSupplierIdentifierTypeCommand,
    ) -> SupplierIdentifierTypeRecord:
        """function handle."""
        _require_tenant_admin(self._grants, context)
        name = None if command.name is None else prepare_identifier_type_name(command.name)
        name_es = prepare_identifier_type_name_es(command.name_es) if command.set_name_es else None
        try:
            record = self._repo.update_supplier_identifier_type(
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
