"""Complete a physical count: open → upsert lines → close → auto-adjust (P0/P2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    AdjustInventoryCountLineRequest,
    CloseInventoryCountRequest,
    InventoryCountSnapshot,
    InventoryCountWriter,
    OpenInventoryCountRequest,
    UpsertInventoryCountLineRequest,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.counts.errors import CountNotFoundError
from piggies_vetpharma_track.domain.counts.policy import (
    is_within_tolerance,
    requires_distinct_approver,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import COUNTS_MANAGE

DEFAULT_COUNT_REASON = "PHYSICAL_COUNT"


@dataclass(frozen=True, slots=True)
class CompleteInventoryCountLine:
    """One counted item on a complete-count request."""

    item_id: UUID
    counted_qty: Decimal
    quantity_uom: str


@dataclass(frozen=True, slots=True)
class CompleteInventoryCountCommand:
    """Application command: record counted qtys and reconcile in one Unit of Work."""

    bin_id: UUID
    lines: tuple[CompleteInventoryCountLine, ...]
    occurred_at: datetime
    actor_user_id: UUID
    reason_code: str = DEFAULT_COUNT_REASON
    approved_by_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CompleteInventoryCountResult:
    """Closed count snapshot plus auto-adjust outcome flags."""

    count: InventoryCountSnapshot
    adjusted: bool
    adjustment_transaction_id: UUID | None
    within_tolerance: bool = False
    needs_approver: bool = False


class CompleteInventoryCountHandler:
    """Authorize once, then open/upsert/close and auto-adjust per tenant policy."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        settings: TenantSettingsRepository,
        uow: UnitOfWork,
        uom: UomCompatibilityService | None = None,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._settings = settings
        self._uow = uow
        self._uom = uom

    def handle(  # pylint: disable=too-many-locals
        self,
        *,
        context: AuthContext,
        command: CompleteInventoryCountCommand,
    ) -> CompleteInventoryCountResult:
        """function handle."""
        if not command.lines:
            raise CountNotFoundError(
                message="Complete count requires at least one line",
                details={"bin_id": str(command.bin_id)},
            )

        location = AuthorizeSiteActionCommand(
            location=LocationScopeRef(bin_id=command.bin_id),
        )
        self._authorizer.assert_ledger_write(
            context,
            location,
            COUNTS_MANAGE,
        )

        policy = self._settings.get(tenant_id=context.tenant_id)
        approved_by = command.approved_by_user_id or command.actor_user_id
        if approved_by != context.user_id:
            self._authorizer.assert_user_can_approve(
                tenant_id=context.tenant_id,
                user_id=approved_by,
                command=location,
            )

        reason = (command.reason_code or DEFAULT_COUNT_REASON).strip() or DEFAULT_COUNT_REASON

        try:
            opened = self._writer.open(
                tenant_id=context.tenant_id,
                request=OpenInventoryCountRequest(
                    bin_id=command.bin_id,
                    opened_at=command.occurred_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            for line_in in command.lines:
                counted_qty = line_in.counted_qty
                quantity_uom = line_in.quantity_uom.strip()
                entered_qty: Decimal | None = None
                entered_uom: str | None = None
                if self._uom is not None:
                    resolved, is_feed = self._uom.resolve_for_bin(
                        tenant_id=context.tenant_id,
                        item_id=line_in.item_id,
                        bin_id=command.bin_id,
                        quantity=counted_qty,
                        quantity_uom=quantity_uom,
                        operation="count",
                    )
                    counted_qty = resolved.base_quantity
                    quantity_uom = resolved.base_uom
                    if is_feed or resolved.entered_uom != resolved.base_uom:
                        entered_qty = resolved.entered_quantity
                        entered_uom = resolved.entered_uom
                self._writer.upsert_line(
                    tenant_id=context.tenant_id,
                    request=UpsertInventoryCountLineRequest(
                        count_id=opened.count_id,
                        item_id=line_in.item_id,
                        counted_qty=counted_qty,
                        quantity_uom=quantity_uom,
                        entered_qty=entered_qty,
                        entered_uom=entered_uom,
                    ),
                )
            closed = self._writer.close(
                tenant_id=context.tenant_id,
                request=CloseInventoryCountRequest(
                    count_id=opened.count_id,
                    closed_at=command.occurred_at,
                    closed_by_user_id=command.actor_user_id,
                ),
            )

            adjusted = False
            txn_id: UUID | None = None
            within_tolerance = False
            needs_approver = False

            for line in closed.lines:
                variance = line.variance
                if variance is None or variance == 0:
                    continue
                if is_within_tolerance(
                    variance=variance,
                    tolerance=policy.count_variance_tolerance,
                ):
                    within_tolerance = True
                    continue
                if (
                    requires_distinct_approver(
                        variance=variance,
                        approver_threshold=policy.count_approver_threshold,
                    )
                    and approved_by == command.actor_user_id
                ):
                    needs_approver = True
                    continue

                result = self._writer.adjust_line(
                    tenant_id=context.tenant_id,
                    request=AdjustInventoryCountLineRequest(
                        count_id=closed.count_id,
                        line_id=line.line_id,
                        reason_code=reason,
                        approved_by_user_id=approved_by,
                        actor_user_id=command.actor_user_id,
                        occurred_at=command.occurred_at,
                    ),
                )
                closed = result.count
                if txn_id is None:
                    txn_id = result.transaction_id
                adjusted = True

            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise

        return CompleteInventoryCountResult(
            count=closed,
            adjusted=adjusted,
            adjustment_transaction_id=txn_id,
            within_tolerance=within_tolerance and not adjusted and not needs_approver,
            needs_approver=needs_approver,
        )
