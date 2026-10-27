"""ListUserActivityHandler: tenant_admin gate, filters, unknown user."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.user_activity import (
    UserActivityEvent,
    UserActivityPage,
    UserActivityQuery,
)
from piggies_vetpharma_track.application.use_cases.list_user_activity import (
    InvalidActivityFilterError,
    ListUserActivityCommand,
    ListUserActivityHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError, UserNotFoundError


class _Grants:
    def __init__(self, *, admin: bool) -> None:
        self._admin = admin

    def list_for_user(self, *, tenant_id, user_id):  # noqa: ANN001
        del tenant_id, user_id
        if not self._admin:
            return ()
        return (SiteRoleGrant(role_code="tenant_admin", site_id=uuid4()),)


class _Activity:
    def __init__(
        self,
        *,
        events: tuple[UserActivityEvent, ...] = (),
        user_found: bool = True,
    ) -> None:
        self._events = events
        self._user_found = user_found
        self.last_query: UserActivityQuery | None = None

    def list_for_user(self, *, tenant_id, user_id, query: UserActivityQuery):  # noqa: ANN001
        del tenant_id, user_id
        self.last_query = query
        return UserActivityPage(user_found=self._user_found, events=self._events)


def _ctx() -> AuthContext:
    return AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="admin@example.com",
        role_codes=("tenant_admin",),
        site_role_grants=(SiteRoleGrant(role_code="tenant_admin", site_id=uuid4()),),
    )


def test_requires_tenant_admin() -> None:
    handler = ListUserActivityHandler(activity=_Activity(), grants=_Grants(admin=False))
    with pytest.raises(AuthorizationError):
        handler.handle(_ctx(), ListUserActivityCommand(user_id=uuid4()))


def test_unknown_user_raises() -> None:
    handler = ListUserActivityHandler(
        activity=_Activity(user_found=False),
        grants=_Grants(admin=True),
    )
    with pytest.raises(UserNotFoundError):
        handler.handle(_ctx(), ListUserActivityCommand(user_id=uuid4()))


def test_empty_events_when_user_exists() -> None:
    handler = ListUserActivityHandler(activity=_Activity(events=()), grants=_Grants(admin=True))
    assert handler.handle(_ctx(), ListUserActivityCommand(user_id=uuid4())) == ()


def test_returns_events() -> None:
    event = UserActivityEvent(
        occurred_at=datetime.now(tz=UTC),
        kind="membership_created",
        ref_type="app_user",
        ref_id=uuid4(),
        details={"email": "a@example.com"},
    )
    handler = ListUserActivityHandler(activity=_Activity(events=(event,)), grants=_Grants(admin=True))
    items = handler.handle(_ctx(), ListUserActivityCommand(user_id=uuid4(), limit=10))
    assert items == (event,)


def test_forwards_kinds_and_window() -> None:
    activity = _Activity()
    handler = ListUserActivityHandler(activity=activity, grants=_Grants(admin=True))
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = start + timedelta(days=7)
    handler.handle(
        _ctx(),
        ListUserActivityCommand(
            user_id=uuid4(),
            kinds=("role_granted", "vfd_issued"),
            occurred_from=start,
            occurred_to=end,
        ),
    )
    assert activity.last_query is not None
    assert activity.last_query.kinds == frozenset({"role_granted", "vfd_issued"})
    assert activity.last_query.occurred_from == start
    assert activity.last_query.occurred_to == end


def test_rejects_unknown_kind() -> None:
    handler = ListUserActivityHandler(activity=_Activity(), grants=_Grants(admin=True))
    with pytest.raises(InvalidActivityFilterError, match="Unknown activity kinds"):
        handler.handle(_ctx(), ListUserActivityCommand(user_id=uuid4(), kinds=("nope",)))


def test_rejects_inverted_window() -> None:
    handler = ListUserActivityHandler(activity=_Activity(), grants=_Grants(admin=True))
    start = datetime(2026, 2, 1, tzinfo=UTC)
    end = datetime(2026, 1, 1, tzinfo=UTC)
    with pytest.raises(InvalidActivityFilterError, match="from"):
        handler.handle(
            _ctx(),
            ListUserActivityCommand(user_id=uuid4(), occurred_from=start, occurred_to=end),
        )
