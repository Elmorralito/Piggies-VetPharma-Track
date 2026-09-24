"""Port: animal groups and VFD issue/revoke (FR-8.x / DEC-7)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AnimalGroupSnapshot:
    """class AnimalGroupSnapshot."""

    id: UUID
    site_id: UUID
    code: str
    name: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class CreateAnimalGroupRequest:
    """class CreateAnimalGroupRequest."""

    site_id: UUID
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class UpdateAnimalGroupRequest:
    """Partial animal-group update; omitted fields stay unchanged."""

    name: str | None = None
    code: str | None = None
    is_active: bool | None = None


# pylint: disable-next=too-many-instance-attributes
@dataclass(frozen=True, slots=True)
class VfdSnapshotView:
    """Immutable VFD version row for API responses."""

    id: UUID
    authorization_code: str
    version: int
    item_id: UUID
    animal_group_id: UUID
    dose_limit: Decimal
    dose_uom: str
    valid_from: datetime
    valid_to: datetime
    revoked_at: datetime | None
    issued_by_user_id: UUID | None


# pylint: disable-next=too-many-instance-attributes
@dataclass(frozen=True, slots=True)
class IssueVfdRequest:
    """class IssueVfdRequest."""

    authorization_code: str
    item_id: UUID
    animal_group_id: UUID
    dose_limit: Decimal
    dose_uom: str
    valid_from: datetime
    valid_to: datetime
    issued_by_user_id: UUID | None = None


class ComplianceRepository(Protocol):
    """Tenant-scoped animal-group and VFD persistence."""

    def list_animal_groups(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
    ) -> tuple[AnimalGroupSnapshot, ...]: ...

    def create_animal_group(
        self,
        *,
        tenant_id: UUID,
        request: CreateAnimalGroupRequest,
    ) -> AnimalGroupSnapshot: ...

    def update_animal_group(
        self,
        *,
        tenant_id: UUID,
        animal_group_id: UUID,
        request: UpdateAnimalGroupRequest,
    ) -> AnimalGroupSnapshot: ...

    def get_animal_group(
        self,
        *,
        tenant_id: UUID,
        animal_group_id: UUID,
    ) -> AnimalGroupSnapshot: ...

    def list_vfds(
        self,
        *,
        tenant_id: UUID,
        animal_group_id: UUID | None = None,
        site_id: UUID | None = None,
    ) -> tuple[VfdSnapshotView, ...]: ...

    def issue_vfd(
        self,
        *,
        tenant_id: UUID,
        request: IssueVfdRequest,
    ) -> VfdSnapshotView: ...

    def revoke_vfd(
        self,
        *,
        tenant_id: UUID,
        vfd_id: UUID,
        revoked_at: datetime,
    ) -> VfdSnapshotView: ...

    def get_vfd(
        self,
        *,
        tenant_id: UUID,
        vfd_id: UUID,
    ) -> VfdSnapshotView: ...
