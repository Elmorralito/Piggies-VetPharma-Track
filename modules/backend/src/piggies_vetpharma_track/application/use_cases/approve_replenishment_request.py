"""Approve a draft replenishment request with optimistic versioning (FR-7.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.replenishment_request import (
    ApproveReplenishmentRequestRequest,
    ReplenishmentRequestSnapshot,
    ReplenishmentRequestWriter,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import REPLENISHMENT_APPROVE


@dataclass(frozen=True, slots=True)
class ApproveReplenishmentRequestCommand:
    """Approve command carrying expected version and decision time."""

    request_id: UUID
    expected_version: int
    decided_at: datetime


class ApproveReplenishmentRequestHandler:
    """Authorize approver at the policy site, then CAS-approve the draft."""

    def __init__(
        self,
        *,
        writer: ReplenishmentRequestWriter,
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
        command: ApproveReplenishmentRequestCommand,
    ) -> ReplenishmentRequestSnapshot:
        """function handle."""
        try:
            current = self._writer.get(
                tenant_id=context.tenant_id,
                request_id=command.request_id,
            )
            self._authorizer.assert_permission(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=current.bin_id)),
                REPLENISHMENT_APPROVE,
            )
            result = self._writer.approve(
                tenant_id=context.tenant_id,
                request=ApproveReplenishmentRequestRequest(
                    request_id=command.request_id,
                    expected_version=command.expected_version,
                    decided_at=command.decided_at,
                    decided_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
