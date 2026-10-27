"""Unit tests for Cognito disable outbox sink."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from piggies_vetpharma_track.infrastructure.workers.platform_identity_sink import (
    build_platform_identity_sink,
)


class _FakeAdmin:
    def __init__(self) -> None:
        self.disabled: list[str] = []

    def disable_user_by_email(self, *, email: str) -> None:
        self.disabled.append(email)


def _event(*, email: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        event_type="identity.user_deactivated",
        payload={"email": email, "user_id": str(uuid4())},
    )


def test_deactivated_event_disables_when_no_active_memberships(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._active_memberships_for_email",
        lambda _factory, _email: 0,
    )
    sink = build_platform_identity_sink(session_factory=object(), cognito_admin=admin)  # type: ignore[arg-type]
    assert sink(_event(email="ops@example.com")) is True  # type: ignore[arg-type]
    assert admin.disabled == ["ops@example.com"]


def test_deactivated_event_skips_when_other_tenants_active(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._active_memberships_for_email",
        lambda _factory, _email: 2,
    )
    sink = build_platform_identity_sink(session_factory=object(), cognito_admin=admin)  # type: ignore[arg-type]
    assert sink(_event(email="ops@example.com")) is True  # type: ignore[arg-type]
    assert admin.disabled == []
