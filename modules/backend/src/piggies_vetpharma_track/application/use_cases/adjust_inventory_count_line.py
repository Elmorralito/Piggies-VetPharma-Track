"""Post a count-sourced ledger adjustment (FR-6.2 / FR-6.4 / NFR-4.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    AdjustInventoryCountLineRequest,
    AdjustInventoryCountLineResult,
    InventoryCountWriter,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext


@dataclass(frozen=True, slots=True)
class AdjustInventoryCountLineCommand:
    """Application command: adjust stock from a closed count line variance."""

    count_id: UUID
    line_id: UUID
    reason_code: str
    approved_by_user_id: UUID
    actor_user_id: UUID
    occurred_at: datetime
    corrects_transaction_id: UUID | None = None


class AdjustInventoryCountLineHandler:
    """Authorize at the count's site, then post the audited ledger adjustment."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: AdjustInventoryCountLineCommand,
    ) -> AdjustInventoryCountLineResult:
        current = self._writer.get(
            tenant_id=context.tenant_id,
            count_id=command.count_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=current.bin_id)),
        )
        self._authorizer.assert_user_can_approve(
            tenant_id=context.tenant_id,
            user_id=command.approved_by_user_id,
            command=AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=current.bin_id)),
        )
        try:
            result = self._writer.adjust_line(
                tenant_id=context.tenant_id,
                request=AdjustInventoryCountLineRequest(
                    count_id=command.count_id,
                    line_id=command.line_id,
                    reason_code=command.reason_code,
                    approved_by_user_id=command.approved_by_user_id,
                    actor_user_id=command.actor_user_id,
                    occurred_at=command.occurred_at,
                    corrects_transaction_id=command.corrects_transaction_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
