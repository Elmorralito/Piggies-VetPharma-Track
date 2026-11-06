"""Unit tests for Cognito invite/disable outbox sink."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from piggies_vetpharma_track.infrastructure.workers.platform_identity_sink import (
    build_platform_identity_sink,
)


class _FakeAdmin:
    def __init__(self) -> None:
        self.disabled: list[str] = []
        self.invited: list[str] = []

    def invite_user_by_email(self, *, email: str) -> None:
        self.invited.append(email)

    def disable_user_by_email(self, *, email: str) -> None:
        self.disabled.append(email)


def _deactivated(*, email: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        tenant_id=uuid4(),
        event_type="identity.user_deactivated",
        payload={"email": email, "user_id": str(uuid4())},
    )


def _created(*, email: str, send_invite: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        tenant_id=uuid4(),
        event_type="identity.user_created",
        payload={
            "email": email,
            "user_id": str(uuid4()),
            "send_platform_invite": send_invite,
        },
    )


def test_deactivated_event_disables_when_no_active_memberships(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._active_memberships_for_email",
        lambda _factory, _email: 0,
    )
    sink = build_platform_identity_sink(session_factory=object(), cognito_admin=admin)  # type: ignore[arg-type]
    assert sink(_deactivated(email="ops@example.com")) is True  # type: ignore[arg-type]
    assert admin.disabled == ["ops@example.com"]


def test_deactivated_event_skips_when_other_tenants_active(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._active_memberships_for_email",
        lambda _factory, _email: 2,
    )
    sink = build_platform_identity_sink(session_factory=object(), cognito_admin=admin)  # type: ignore[arg-type]
    assert sink(_deactivated(email="ops@example.com")) is True  # type: ignore[arg-type]
    assert admin.disabled == []


def test_created_event_invites_when_admin_tenant_allowlisted(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._tenant_slug",
        lambda _factory, _tenant_id: "admin",
    )
    sink = build_platform_identity_sink(
        session_factory=object(),  # type: ignore[arg-type]
        cognito_admin=admin,
        invite_tenant_slugs=frozenset({"admin"}),
    )
    assert sink(_created(email="new@example.com", send_invite=True)) is True  # type: ignore[arg-type]
    assert admin.invited == ["new@example.com"]


def test_created_event_skips_invite_for_non_admin_tenant(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._tenant_slug",
        lambda _factory, _tenant_id: "farm-a",
    )
    sink = build_platform_identity_sink(
        session_factory=object(),  # type: ignore[arg-type]
        cognito_admin=admin,
        invite_tenant_slugs=frozenset({"admin"}),
    )
    assert sink(_created(email="new@example.com", send_invite=True)) is True  # type: ignore[arg-type]
    assert admin.invited == []


def test_created_event_skips_invite_when_allowlist_empty(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._tenant_slug",
        lambda _factory, _tenant_id: "admin",
    )
    sink = build_platform_identity_sink(session_factory=object(), cognito_admin=admin)  # type: ignore[arg-type]
    assert sink(_created(email="new@example.com", send_invite=True)) is True  # type: ignore[arg-type]
    assert admin.invited == []


def test_created_event_skips_invite_when_flag_false(monkeypatch) -> None:
    admin = _FakeAdmin()
    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.workers.platform_identity_sink._tenant_slug",
        lambda _factory, _tenant_id: "admin",
    )
    sink = build_platform_identity_sink(
        session_factory=object(),  # type: ignore[arg-type]
        cognito_admin=admin,
        invite_tenant_slugs=frozenset({"admin"}),
    )
    assert sink(_created(email="new@example.com", send_invite=False)) is True  # type: ignore[arg-type]
    assert admin.invited == []
