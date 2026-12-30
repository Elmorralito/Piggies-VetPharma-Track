"""VFD applicability at a transaction timestamp (FR-8.1 / DEC-7).

v1 decisions (DEC-1 / DEC-7):
- Callers must supply an explicit ``vfd_id`` (no auto-pick among overlaps).
- Amendments are immutable version rows; revocation uses ``revoked_at``,
  never by rewriting ``valid_to``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.domain.compliance.errors import VfdNotApplicableError


@dataclass(frozen=True, slots=True)
class VfdSnapshot:  # pylint: disable=too-many-instance-attributes
    """Immutable facts needed to evaluate authorization at write time."""

    vfd_id: UUID
    item_id: UUID
    animal_group_id: UUID
    version: int
    valid_from: datetime
    valid_to: datetime
    revoked_at: datetime | None
    animal_group_site_id: UUID | None = None
    animal_group_is_active: bool = True


def assert_vfd_applicable_at(
    *,
    vfd: VfdSnapshot,
    item_id: UUID,
    occurred_at: datetime,
    bin_site_id: UUID | None = None,
    evaluated_at: datetime | None = None,
) -> None:
    """Raise when the VFD cannot authorize consumption at ``occurred_at``."""
    if vfd.item_id != item_id:
        raise VfdNotApplicableError(
            "VFD does not authorize this product",
            details={
                "vfd_id": str(vfd.vfd_id),
                "vfd_item_id": str(vfd.item_id),
                "item_id": str(item_id),
            },
        )
    if not vfd.animal_group_is_active:
        raise VfdNotApplicableError(
            "VFD animal group is inactive",
            details={
                "vfd_id": str(vfd.vfd_id),
                "animal_group_id": str(vfd.animal_group_id),
            },
        )
    if bin_site_id is not None and vfd.animal_group_site_id is not None and vfd.animal_group_site_id != bin_site_id:
        raise VfdNotApplicableError(
            "VFD animal group belongs to a different site than the consumption bin",
            details={
                "vfd_id": str(vfd.vfd_id),
                "vfd_site_id": str(vfd.animal_group_site_id),
                "bin_site_id": str(bin_site_id),
            },
        )
    if vfd.revoked_at is not None:
        raise VfdNotApplicableError(
            "VFD has been revoked and cannot authorize consumption",
            details={
                "vfd_id": str(vfd.vfd_id),
                "revoked_at": vfd.revoked_at.isoformat(),
                "occurred_at": occurred_at.isoformat(),
            },
        )
    if evaluated_at is not None and evaluated_at > vfd.valid_to:
        raise VfdNotApplicableError(
            "VFD has expired and cannot authorize new consumption",
            details={
                "vfd_id": str(vfd.vfd_id),
                "valid_to": vfd.valid_to.isoformat(),
                "evaluated_at": evaluated_at.isoformat(),
            },
        )
    if occurred_at < vfd.valid_from or occurred_at > vfd.valid_to:
        raise VfdNotApplicableError(
            "VFD is not valid at the transaction timestamp",
            details={
                "vfd_id": str(vfd.vfd_id),
                "valid_from": vfd.valid_from.isoformat(),
                "valid_to": vfd.valid_to.isoformat(),
                "occurred_at": occurred_at.isoformat(),
            },
        )
