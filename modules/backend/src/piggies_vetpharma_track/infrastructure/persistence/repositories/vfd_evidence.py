"""SQLAlchemy adapter: reconstruct VFD consumption evidence (NFR-4.2)."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.vfd_evidence import (
    VfdEvidenceLeg,
    VfdEvidenceReconstructionRequest,
    VfdEvidenceReconstructionResult,
)
from piggies_vetpharma_track.domain.compliance import (
    VfdEvidenceNotFoundError,
    net_consumed_dose,
)
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import Vfd
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction


class SqlAlchemyVfdEvidenceQuery:
    """Rebuild authorization history from VFD + ledger facts (no engineer DB access)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def reconstruct(
        self,
        *,
        tenant_id: UUID,
        request: VfdEvidenceReconstructionRequest,
    ) -> VfdEvidenceReconstructionResult:
        """Net dose always spans the whole VFD, even when legs are filtered to one row."""
        vfd = self._session.execute(
            select(Vfd).where(Vfd.tenant_id == tenant_id, Vfd.id == request.vfd_id)
        ).scalar_one_or_none()
        if vfd is None:
            raise VfdEvidenceNotFoundError(
                "VFD not found for evidence reconstruction",
                details={"vfd_id": str(request.vfd_id)},
            )

        stmt = (
            select(InputTransaction)
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.vfd_id == request.vfd_id,
            )
            .order_by(InputTransaction.occurred_at.asc(), InputTransaction.id.asc())
        )
        if request.input_transaction_id is not None:
            stmt = stmt.where(InputTransaction.id == request.input_transaction_id)

        rows = self._session.execute(stmt).scalars().all()
        if request.input_transaction_id is not None and not rows:
            raise VfdEvidenceNotFoundError(
                "No ledger evidence for the requested transaction under this VFD",
                details={
                    "vfd_id": str(request.vfd_id),
                    "input_transaction_id": str(request.input_transaction_id),
                },
            )

        legs = tuple(
            VfdEvidenceLeg(
                input_transaction_id=row.id,
                movement_type=row.movement_type,
                item_id=row.item_id,
                animal_group_id=row.animal_group_id,  # type: ignore[arg-type]
                quantity=Decimal(str(row.quantity)),
                quantity_uom=row.quantity_uom,
                occurred_at=row.occurred_at,
                actor_user_id=row.actor_user_id,
                vfd_id=row.vfd_id,  # type: ignore[arg-type]
                vfd_version=int(row.vfd_version),  # type: ignore[arg-type]
                corrects_transaction_id=row.corrects_transaction_id,
            )
            for row in rows
        )
        all_qty = (
            self._session.execute(
                select(InputTransaction.quantity).where(
                    InputTransaction.tenant_id == tenant_id,
                    InputTransaction.vfd_id == request.vfd_id,
                )
            )
            .scalars()
            .all()
        )
        return VfdEvidenceReconstructionResult(
            vfd_id=vfd.id,
            authorization_code=vfd.authorization_code,
            vfd_version=vfd.version,
            item_id=vfd.item_id,
            animal_group_id=vfd.animal_group_id,
            dose_limit=Decimal(str(vfd.dose_limit)),
            dose_uom=vfd.dose_uom,
            valid_from=vfd.valid_from,
            valid_to=vfd.valid_to,
            revoked_at=vfd.revoked_at,
            net_consumed_dose=net_consumed_dose(
                signed_ledger_quantities=[Decimal(str(q)) for q in all_qty],
            ),
            legs=legs,
        )
