"""Animal-group and VFD list/write use cases (FR-8.x / DEC-7)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.compliance import (
    AnimalGroupSnapshot,
    ComplianceRepository,
    CreateAnimalGroupRequest,
    IssueVfdRequest,
    UpdateAnimalGroupRequest,
    VfdSnapshotView,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import VFD_READ


@dataclass(frozen=True, slots=True)
class ListAnimalGroupsCommand:
    """class ListAnimalGroupsCommand."""

    site_id: UUID


class ListAnimalGroupsHandler:
    """List animal groups for callers who manage compliance or consume at the site."""

    def __init__(
        self,
        *,
        repo: ComplianceRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListAnimalGroupsCommand,
    ) -> tuple[AnimalGroupSnapshot, ...]:
        """function handle."""
        self._authorizer.assert_any_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=command.site_id)),
            tuple(VFD_READ),
        )
        return self._repo.list_animal_groups(tenant_id=context.tenant_id, site_id=command.site_id)


@dataclass(frozen=True, slots=True)
class CreateAnimalGroupCommand:
    """class CreateAnimalGroupCommand."""

    site_id: UUID
    code: str
    name: str


class CreateAnimalGroupHandler:
    """class CreateAnimalGroupHandler."""

    def __init__(
        self,
        *,
        repo: ComplianceRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateAnimalGroupCommand) -> AnimalGroupSnapshot:
        """function handle."""
        self._authorizer.assert_vfd_manage(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=command.site_id)),
        )
        try:
            result = self._repo.create_animal_group(
                tenant_id=context.tenant_id,
                request=CreateAnimalGroupRequest(
                    site_id=command.site_id,
                    code=command.code,
                    name=command.name,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdateAnimalGroupCommand:
    """Partial update for an animal group."""

    animal_group_id: UUID
    name: str | None = None
    code: str | None = None
    is_active: bool | None = None


class UpdateAnimalGroupHandler:
    """Update animal group fields; requires veterinarian grant at the site."""

    def __init__(
        self,
        *,
        repo: ComplianceRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: UpdateAnimalGroupCommand) -> AnimalGroupSnapshot:
        """function handle."""
        group = self._repo.get_animal_group(
            tenant_id=context.tenant_id,
            animal_group_id=command.animal_group_id,
        )
        self._authorizer.assert_vfd_manage(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=group.site_id)),
        )
        try:
            result = self._repo.update_animal_group(
                tenant_id=context.tenant_id,
                animal_group_id=command.animal_group_id,
                request=UpdateAnimalGroupRequest(
                    name=command.name,
                    code=command.code,
                    is_active=command.is_active,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class ListVfdsCommand:
    """class ListVfdsCommand."""

    animal_group_id: UUID | None = None
    site_id: UUID | None = None


class ListVfdsHandler:
    """List VFDs for callers who manage compliance or consume at the site."""

    def __init__(
        self,
        *,
        repo: ComplianceRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: ListVfdsCommand) -> tuple[VfdSnapshotView, ...]:
        """Require consume or compliance at the requested site (or the group's site)."""
        if command.animal_group_id is None and command.site_id is None:
            raise ValueError("animal_group_id or site_id is required")
        if command.site_id is None:
            if command.animal_group_id is None:
                raise ValueError("animal_group_id or site_id is required")
            group = self._repo.get_animal_group(
                tenant_id=context.tenant_id,
                animal_group_id=command.animal_group_id,
            )
            site_id = group.site_id
        else:
            site_id = command.site_id
        self._authorizer.assert_any_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=site_id)),
            tuple(VFD_READ),
        )
        return self._repo.list_vfds(
            tenant_id=context.tenant_id,
            animal_group_id=command.animal_group_id,
            site_id=command.site_id,
        )


@dataclass(frozen=True, slots=True)
class IssueVfdCommand:
    """class IssueVfdCommand."""

    authorization_code: str
    item_id: UUID
    animal_group_id: UUID
    dose_limit: Decimal
    dose_uom: str
    valid_from: datetime
    valid_to: datetime


class IssueVfdHandler:
    """class IssueVfdHandler."""

    def __init__(
        self,
        *,
        repo: ComplianceRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: IssueVfdCommand) -> VfdSnapshotView:
        """function handle."""
        group = self._repo.get_animal_group(
            tenant_id=context.tenant_id,
            animal_group_id=command.animal_group_id,
        )
        self._authorizer.assert_vfd_manage(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=group.site_id)),
        )
        try:
            result = self._repo.issue_vfd(
                tenant_id=context.tenant_id,
                request=IssueVfdRequest(
                    authorization_code=command.authorization_code,
                    item_id=command.item_id,
                    animal_group_id=command.animal_group_id,
                    dose_limit=command.dose_limit,
                    dose_uom=command.dose_uom,
                    valid_from=command.valid_from,
                    valid_to=command.valid_to,
                    issued_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class RevokeVfdCommand:
    """class RevokeVfdCommand."""

    vfd_id: UUID
    revoked_at: datetime


class RevokeVfdHandler:
    """class RevokeVfdHandler."""

    def __init__(
        self,
        *,
        repo: ComplianceRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: RevokeVfdCommand) -> VfdSnapshotView:
        """function handle."""
        vfd = self._repo.get_vfd(tenant_id=context.tenant_id, vfd_id=command.vfd_id)
        group = self._repo.get_animal_group(
            tenant_id=context.tenant_id,
            animal_group_id=vfd.animal_group_id,
        )
        self._authorizer.assert_vfd_manage(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=group.site_id)),
        )
        try:
            result = self._repo.revoke_vfd(
                tenant_id=context.tenant_id,
                vfd_id=command.vfd_id,
                revoked_at=command.revoked_at,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
