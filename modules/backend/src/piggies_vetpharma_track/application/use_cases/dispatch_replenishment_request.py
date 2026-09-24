"""Dispatch an approved replenishment request (FR-7.3).

Creates no downstream purchase action when the request is not approved
(``DispatchNotApprovedError`` → HTTP 403). Successful dispatch is a state
transition only in this revision — PO creation remains a follow-up.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.replenishment_request import (
    DispatchReplenishmentRequestRequest,
    ReplenishmentRequestSnapshot,
    ReplenishmentRequestWriter,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.replenishment import assert_can_dispatch


@dataclass(frozen=True, slots=True)
class DispatchReplenishmentRequestCommand:
    """Dispatch command with wall-clock time."""

    request_id: UUID
    dispatched_at: datetime


class DispatchReplenishmentRequestHandler:
    """Require approved status + inventory_manager at site; then dispatch."""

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
        command: DispatchReplenishmentRequestCommand,
    ) -> ReplenishmentRequestSnapshot:
        """function handle."""
        try:
            current = self._writer.get(
                tenant_id=context.tenant_id,
                request_id=command.request_id,
            )
            # FR-7.3: unapproved dispatch fails closed with 403 before any write.
            if current.status != "dispatched":
                assert_can_dispatch(current_status=current.status)
            self._authorizer.assert_dispatch(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=current.bin_id)),
            )
            result = self._writer.dispatch(
                tenant_id=context.tenant_id,
                request=DispatchReplenishmentRequestRequest(
                    request_id=command.request_id,
                    dispatched_at=command.dispatched_at,
                    dispatched_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
