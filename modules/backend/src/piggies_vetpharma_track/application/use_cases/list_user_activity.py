"""Compose per-user activity for tenant admins (read-time, no activity table)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.user_activity import (
    ACTIVITY_KINDS,
    UserActivityEvent,
    UserActivityQuery,
    UserActivityRepository,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin
from piggies_vetpharma_track.domain.identity.errors import UserNotFoundError


class InvalidActivityFilterError(Exception):
    """Client sent an unknown kind or an inverted date window."""

    error_code = "VALIDATION_ERROR"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class ListUserActivityCommand:
    """Load the activity timeline for one directory user."""

    user_id: UUID
    limit: int = 50
    kinds: tuple[str, ...] = ()
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None


class ListUserActivityHandler:
    """Tenant-admin only. Projects activity from existing OLTP facts."""

    def __init__(
        self,
        *,
        activity: UserActivityRepository,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._activity = activity
        self._grants = grants

    def handle(self, context: AuthContext, command: ListUserActivityCommand) -> tuple[UserActivityEvent, ...]:
        """Return newest-first events (possibly empty when filters exclude all)."""
        live = self._grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        assert_is_tenant_admin(live)

        kinds_set: frozenset[str] | None = None
        if command.kinds:
            unknown = sorted(set(command.kinds) - ACTIVITY_KINDS)
            if unknown:
                msg = f"Unknown activity kinds: {', '.join(unknown)}"
                raise InvalidActivityFilterError(msg)
            kinds_set = frozenset(command.kinds)

        if (
            command.occurred_from is not None
            and command.occurred_to is not None
            and command.occurred_from > command.occurred_to
        ):
            raise InvalidActivityFilterError("`from` must be <= `to`")

        page = self._activity.list_for_user(
            tenant_id=context.tenant_id,
            user_id=command.user_id,
            query=UserActivityQuery(
                limit=max(1, min(command.limit, 200)),
                kinds=kinds_set,
                occurred_from=command.occurred_from,
                occurred_to=command.occurred_to,
            ),
        )
        if not page.user_found:
            raise UserNotFoundError(details={"user_id": str(command.user_id)})
        return page.events
