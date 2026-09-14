"""Port for immutable VFD consumption evidence reconstruction (NFR-4.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class VfdEvidenceLeg:  # pylint: disable=too-many-instance-attributes
    """One ledger fact tied to a VFD authorization."""

    input_transaction_id: UUID
    movement_type: str
    item_id: UUID
    animal_group_id: UUID
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    actor_user_id: UUID | None
    vfd_id: UUID
    vfd_version: int
    corrects_transaction_id: UUID | None


@dataclass(frozen=True, slots=True)
class VfdEvidenceReconstructionRequest:
    """Evidence lookup for one VFD, optionally narrowed to a single ledger row."""

    vfd_id: UUID
    input_transaction_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class VfdEvidenceReconstructionResult:  # pylint: disable=too-many-instance-attributes
    """Authorization facts as stored, plus every ledger leg written under them."""

    vfd_id: UUID
    authorization_code: str
    vfd_version: int
    item_id: UUID
    animal_group_id: UUID
    dose_limit: Decimal
    dose_uom: str
    valid_from: datetime
    valid_to: datetime
    revoked_at: datetime | None
    net_consumed_dose: Decimal
    legs: tuple[VfdEvidenceLeg, ...]


class VfdEvidenceQuery(Protocol):
    """Read-only reconstruction of VFD authorization from immutable facts."""

    def reconstruct(
        self,
        *,
        tenant_id: UUID,
        request: VfdEvidenceReconstructionRequest,
    ) -> VfdEvidenceReconstructionResult:
        """Answer historical authorization from stored facts alone."""
