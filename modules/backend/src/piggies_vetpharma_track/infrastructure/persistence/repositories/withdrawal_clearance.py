"""SQLAlchemy adapter: live withdrawal clearance (FR-8.3)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.withdrawal_clearance import (
    WithdrawalClearanceRequest,
    WithdrawalClearanceResult,
)
from piggies_vetpharma_track.domain.compliance import (
    AnimalGroupNotFoundError,
    TreatmentFact,
    derive_withdrawal_clearance,
)
from piggies_vetpharma_track.domain.ledger import MOVEMENT_TYPE_CONSUMPTION
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import MedicalProduct
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import AnimalGroup
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Site


class SqlAlchemyWithdrawalClearanceQuery:
    """Derive clearance from consumption ledger facts + product withdrawal_days."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def query(
        self,
        *,
        tenant_id: UUID,
        request: WithdrawalClearanceRequest,
    ) -> WithdrawalClearanceResult:
        """Read consumption facts on every call; nothing about clearance is cached."""
        group_row = self._session.execute(
            select(AnimalGroup.site_id).where(
                AnimalGroup.tenant_id == tenant_id,
                AnimalGroup.id == request.animal_group_id,
            )
        ).one_or_none()
        if group_row is None:
            raise AnimalGroupNotFoundError(
                "animal group not found",
                details={"animal_group_id": str(request.animal_group_id)},
            )
        site_id = group_row[0]
        timezone_name = self._session.execute(
            select(Site.timezone).where(Site.tenant_id == tenant_id, Site.id == site_id)
        ).scalar_one()

        withdrawal_days = self._session.execute(
            select(MedicalProduct.withdrawal_days).where(
                MedicalProduct.tenant_id == tenant_id,
                MedicalProduct.id == request.item_id,
            )
        ).scalar_one_or_none()
        if withdrawal_days is None:
            withdrawal_days = 0

        # Treatment facts = consumption rows for this group+item (not VFD issuance).
        occurred_ats = (
            self._session.execute(
                select(InputTransaction.occurred_at).where(
                    InputTransaction.tenant_id == tenant_id,
                    InputTransaction.animal_group_id == request.animal_group_id,
                    InputTransaction.item_id == request.item_id,
                    InputTransaction.movement_type == MOVEMENT_TYPE_CONSUMPTION,
                )
            )
            .scalars()
            .all()
        )
        treatments = [
            TreatmentFact(occurred_at=occurred_at, withdrawal_days=int(withdrawal_days)) for occurred_at in occurred_ats
        ]
        clearance = derive_withdrawal_clearance(
            treatments=treatments,
            timezone_name=timezone_name,
            as_of=request.as_of,
        )
        return WithdrawalClearanceResult(
            animal_group_id=request.animal_group_id,
            item_id=request.item_id,
            last_treatment_date=clearance.last_treatment_date,
            clear_date=clearance.clear_date,
            is_clear_now=clearance.is_clear_now,
            as_of_local_date=clearance.as_of_local_date,
            timezone=timezone_name,
        )
