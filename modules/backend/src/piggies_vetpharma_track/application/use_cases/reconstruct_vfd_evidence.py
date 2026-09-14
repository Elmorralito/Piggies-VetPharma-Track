"""Reconstruct immutable VFD consumption evidence (NFR-4.2)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.vfd_evidence import (
    VfdEvidenceQuery,
    VfdEvidenceReconstructionRequest,
    VfdEvidenceReconstructionResult,
)


@dataclass(frozen=True, slots=True)
class ReconstructVfdEvidenceCommand:
    """Application command: rebuild authorization evidence for one VFD."""

    vfd_id: UUID
    input_transaction_id: UUID | None = None


class ReconstructVfdEvidenceHandler:
    """NFR-4.2 read path — answer historical authorization from stored facts."""

    def __init__(self, *, query: VfdEvidenceQuery) -> None:
        self._query = query

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ReconstructVfdEvidenceCommand,
    ) -> VfdEvidenceReconstructionResult:
        """Return stored VFD facts plus their ledger legs; no derived state."""
        return self._query.reconstruct(
            tenant_id=tenant_id,
            request=VfdEvidenceReconstructionRequest(
                vfd_id=command.vfd_id,
                input_transaction_id=command.input_transaction_id,
            ),
        )
