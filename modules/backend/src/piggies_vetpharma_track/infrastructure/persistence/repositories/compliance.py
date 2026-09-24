"""SQLAlchemy adapter: animal groups and VFD issue/revoke (FR-8.x / DEC-7)."""

from __future__ import annotations

import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.compliance import (
    AnimalGroupSnapshot,
    CreateAnimalGroupRequest,
    IssueVfdRequest,
    UpdateAnimalGroupRequest,
    VfdSnapshotView,
)
from piggies_vetpharma_track.domain.compliance.errors import (
    AnimalGroupNotFoundError,
    DuplicateAnimalGroupCodeError,
    VfdAlreadyRevokedError,
    VfdNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import AnimalGroup, Vfd
from piggies_vetpharma_track.infrastructure.persistence.models.location import Site


def _group_snapshot(row: AnimalGroup) -> AnimalGroupSnapshot:
    return AnimalGroupSnapshot(
        id=row.id,
        site_id=row.site_id,
        code=row.code,
        name=row.name,
        is_active=row.is_active,
    )


def _vfd_snapshot(row: Vfd) -> VfdSnapshotView:
    return VfdSnapshotView(
        id=row.id,
        authorization_code=row.authorization_code,
        version=row.version,
        item_id=row.item_id,
        animal_group_id=row.animal_group_id,
        dose_limit=row.dose_limit,
        dose_uom=row.dose_uom,
        valid_from=row.valid_from,
        valid_to=row.valid_to,
        revoked_at=row.revoked_at,
        issued_by_user_id=row.issued_by_user_id,
    )


class SqlAlchemyComplianceRepository:
    """Tenant-scoped animal-group and VFD persistence."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_animal_groups(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
    ) -> tuple[AnimalGroupSnapshot, ...]:
        """function list_animal_groups."""
        rows = (
            self._session.execute(
                select(AnimalGroup)
                .where(
                    AnimalGroup.tenant_id == tenant_id,
                    AnimalGroup.site_id == site_id,
                )
                .order_by(AnimalGroup.code.asc(), AnimalGroup.id.asc())
            )
            .scalars()
            .all()
        )
        return tuple(_group_snapshot(row) for row in rows)

    def create_animal_group(
        self,
        *,
        tenant_id: UUID,
        request: CreateAnimalGroupRequest,
    ) -> AnimalGroupSnapshot:
        """function create_animal_group."""
        site = self._session.execute(
            select(Site.id).where(Site.tenant_id == tenant_id, Site.id == request.site_id)
        ).scalar_one_or_none()
        if site is None:
            from piggies_vetpharma_track.domain.location.errors import LocationNotFoundError

            raise LocationNotFoundError(
                message="Site not found for animal group",
                details={"site_id": str(request.site_id)},
            )
        row = AnimalGroup(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            site_id=request.site_id,
            code=request.code.strip(),
            name=request.name.strip(),
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateAnimalGroupCodeError(details={"code": request.code}) from exc
        return _group_snapshot(row)

    def update_animal_group(
        self,
        *,
        tenant_id: UUID,
        animal_group_id: UUID,
        request: UpdateAnimalGroupRequest,
    ) -> AnimalGroupSnapshot:
        """function update_animal_group."""
        row = self._session.execute(
            select(AnimalGroup).where(
                AnimalGroup.tenant_id == tenant_id,
                AnimalGroup.id == animal_group_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise AnimalGroupNotFoundError(
                "Animal group not found",
                details={"animal_group_id": str(animal_group_id)},
            )
        if request.name is not None:
            row.name = request.name.strip()
        if request.code is not None:
            row.code = request.code.strip()
        if request.is_active is not None:
            row.is_active = request.is_active
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateAnimalGroupCodeError(details={"code": request.code}) from exc
        return _group_snapshot(row)

    def get_animal_group(
        self,
        *,
        tenant_id: UUID,
        animal_group_id: UUID,
    ) -> AnimalGroupSnapshot:
        """function get_animal_group."""
        row = self._session.execute(
            select(AnimalGroup).where(
                AnimalGroup.tenant_id == tenant_id,
                AnimalGroup.id == animal_group_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise AnimalGroupNotFoundError(
                "Animal group not found",
                details={"animal_group_id": str(animal_group_id)},
            )
        return _group_snapshot(row)

    def list_vfds(
        self,
        *,
        tenant_id: UUID,
        animal_group_id: UUID | None = None,
        site_id: UUID | None = None,
    ) -> tuple[VfdSnapshotView, ...]:
        """function list_vfds."""
        statement = select(Vfd).where(Vfd.tenant_id == tenant_id)
        if animal_group_id is not None:
            statement = statement.where(Vfd.animal_group_id == animal_group_id)
        elif site_id is not None:
            statement = statement.join(
                AnimalGroup,
                (AnimalGroup.tenant_id == Vfd.tenant_id) & (AnimalGroup.id == Vfd.animal_group_id),
            ).where(AnimalGroup.site_id == site_id)
        statement = statement.order_by(
            Vfd.authorization_code.asc(),
            Vfd.version.asc(),
            Vfd.id.asc(),
        )
        rows = self._session.execute(statement).scalars().all()
        return tuple(_vfd_snapshot(row) for row in rows)

    def issue_vfd(
        self,
        *,
        tenant_id: UUID,
        request: IssueVfdRequest,
    ) -> VfdSnapshotView:
        """function issue_vfd."""
        self.get_animal_group(tenant_id=tenant_id, animal_group_id=request.animal_group_id)
        next_version = self._session.execute(
            select(Vfd.version)
            .where(
                Vfd.tenant_id == tenant_id,
                Vfd.authorization_code == request.authorization_code.strip(),
            )
            .order_by(Vfd.version.desc())
            .limit(1)
        ).scalar_one_or_none()
        version = 1 if next_version is None else int(next_version) + 1
        row = Vfd(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            authorization_code=request.authorization_code.strip(),
            version=version,
            item_id=request.item_id,
            animal_group_id=request.animal_group_id,
            dose_limit=request.dose_limit,
            dose_uom=request.dose_uom.strip(),
            valid_from=request.valid_from,
            valid_to=request.valid_to,
            revoked_at=None,
            issued_by_user_id=request.issued_by_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return _vfd_snapshot(row)

    def revoke_vfd(
        self,
        *,
        tenant_id: UUID,
        vfd_id: UUID,
        revoked_at: datetime,
    ) -> VfdSnapshotView:
        """function revoke_vfd."""
        row = self._session.execute(
            select(Vfd).where(Vfd.tenant_id == tenant_id, Vfd.id == vfd_id)
        ).scalar_one_or_none()
        if row is None:
            raise VfdNotFoundError()
        if row.revoked_at is not None:
            raise VfdAlreadyRevokedError()
        row.revoked_at = revoked_at
        self._session.flush()
        return _vfd_snapshot(row)

    def get_vfd(
        self,
        *,
        tenant_id: UUID,
        vfd_id: UUID,
    ) -> VfdSnapshotView:
        """function get_vfd."""
        row = self._session.execute(
            select(Vfd).where(Vfd.tenant_id == tenant_id, Vfd.id == vfd_id)
        ).scalar_one_or_none()
        if row is None:
            raise VfdNotFoundError()
        return _vfd_snapshot(row)
