"""Post a count-sourced ledger adjustment (FR-6.2 / FR-6.4 / NFR-4.3 / P2)."""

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
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.counts.errors import (
    CountDistinctApproverRequiredError,
    CountNotFoundError,
    VarianceWithinToleranceError,
)
from piggies_vetpharma_track.domain.counts.policy import (
    is_within_tolerance,
    requires_distinct_approver,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import COUNTS_MANAGE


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
        settings: TenantSettingsRepository,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._settings = settings
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: AdjustInventoryCountLineCommand,
    ) -> AdjustInventoryCountLineResult:
        """function handle."""
        current = self._writer.get(
            tenant_id=context.tenant_id,
            count_id=command.count_id,
        )
        location = AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=current.bin_id))
        self._authorizer.assert_ledger_write(
            context,
            location,
            COUNTS_MANAGE,
        )

        line = next((row for row in current.lines if row.line_id == command.line_id), None)
        if line is None or line.variance is None:
            raise CountNotFoundError(
                message="Inventory count line not found",
                details={"line_id": str(command.line_id)},
            )

        policy = self._settings.get(tenant_id=context.tenant_id)
        if is_within_tolerance(
            variance=line.variance,
            tolerance=policy.count_variance_tolerance,
        ):
            raise VarianceWithinToleranceError(
                details={
                    "variance": str(line.variance),
                    "tolerance": str(policy.count_variance_tolerance),
                },
            )

        if requires_distinct_approver(
            variance=line.variance,
            approver_threshold=policy.count_approver_threshold,
        ):
            if command.approved_by_user_id == command.actor_user_id:
                raise CountDistinctApproverRequiredError(
                    details={
                        "variance": str(line.variance),
                        "approver_threshold": str(policy.count_approver_threshold),
                    },
                )
            self._authorizer.assert_user_can_approve(
                tenant_id=context.tenant_id,
                user_id=command.approved_by_user_id,
                command=location,
            )
        elif command.approved_by_user_id != context.user_id:
            # Below threshold: distinct approver still allowed if they hold the grant.
            self._authorizer.assert_user_can_approve(
                tenant_id=context.tenant_id,
                user_id=command.approved_by_user_id,
                command=location,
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
