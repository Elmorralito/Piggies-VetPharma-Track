"""Compliance API schemas (FR-8.3 / NFR-4.2)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class WithdrawalClearanceResponse(BaseModel):
    """Live withdrawal clearance for an animal group and product (FR-8.3)."""

    animal_group_id: UUID
    item_id: UUID
    last_treatment_date: date | None
    clear_date: date | None
    is_clear_now: bool
    as_of_local_date: date
    timezone: str


class VfdEvidenceLegResponse(BaseModel):
    """One immutable ledger leg recorded under a VFD authorization."""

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


class VfdEvidenceResponse(BaseModel):
    """Reconstructed VFD authorization plus its consumption legs (NFR-4.2)."""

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
    legs: list[VfdEvidenceLegResponse]
