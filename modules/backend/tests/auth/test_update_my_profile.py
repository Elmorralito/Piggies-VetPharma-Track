"""UpdateMyProfileHandler: display name + social password gate."""

from __future__ import annotations

from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.tenant_user_repository import (
    TenantUserRecord,
    UpdateOwnProfileRequest,
)
from piggies_vetpharma_track.application.use_cases.update_my_profile import (
    UpdateMyProfileCommand,
    UpdateMyProfileHandler,
    password_changeable,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import (
    InvalidCredentialsError,
    PasswordChangeNotAllowedError,
)


class _Uow:
    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


class _Passwords:
    def hash(self, password: str) -> str:
        return f"hash:{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == f"hash:{password}"


class _Users:
    def __init__(self) -> None:
        self.record = TenantUserRecord(
            id=uuid4(),
            email="user@example.com",
            admin_label="User",
            display_name="Old Name",
            display_name_provisional=True,
            is_active=True,
            site_role_grants=(),
        )
        self.password_hash = "hash:secret"
        self.last_request: UpdateOwnProfileRequest | None = None

    def get_user(self, *, tenant_id, user_id):  # noqa: ANN001
        del tenant_id, user_id
        return self.record

    def get_password_hash(self, *, tenant_id, user_id):  # noqa: ANN001
        del tenant_id, user_id
        return self.password_hash

    def update_own_profile(self, *, tenant_id, user_id, request: UpdateOwnProfileRequest):  # noqa: ANN001
        del tenant_id, user_id
        self.last_request = request
        if request.display_name is not None:
            self.record = TenantUserRecord(
                id=self.record.id,
                email=self.record.email,
                admin_label=self.record.admin_label,
                display_name=request.display_name,
                display_name_provisional=False,
                is_active=self.record.is_active,
                site_role_grants=self.record.site_role_grants,
            )
        if request.password_hash is not None:
            self.password_hash = request.password_hash
        return self.record


class _Identities:
    def __init__(self, providers: frozenset[str] = frozenset()) -> None:
        self._providers = providers

    def list_providers_for_user(self, *, tenant_id, user_id):  # noqa: ANN001
        del tenant_id, user_id
        return self._providers


def _ctx(user_id=None) -> AuthContext:  # noqa: ANN001
    return AuthContext(
        tenant_id=uuid4(),
        user_id=user_id or uuid4(),
        email="user@example.com",
        role_codes=("inventory_manager",),
        site_role_grants=(SiteRoleGrant(role_code="inventory_manager", site_id=uuid4()),),
    )


def test_password_changeable_blocks_social() -> None:
    assert password_changeable(frozenset()) is True
    assert password_changeable(frozenset({"cognito"})) is False
    assert password_changeable(frozenset({"google"})) is False
    assert password_changeable(frozenset({"github", "cognito"})) is False


def test_updates_display_name() -> None:
    users = _Users()
    handler = UpdateMyProfileHandler(
        users=users,
        identities=_Identities(),
        passwords=_Passwords(),
        uow=_Uow(),
    )
    record = handler.handle(_ctx(), UpdateMyProfileCommand(display_name="New Name"))
    assert record.display_name == "New Name"
    assert record.display_name_provisional is False


def test_social_rejects_password_change() -> None:
    handler = UpdateMyProfileHandler(
        users=_Users(),
        identities=_Identities(frozenset({"google"})),
        passwords=_Passwords(),
        uow=_Uow(),
    )
    with pytest.raises(PasswordChangeNotAllowedError):
        handler.handle(
            _ctx(),
            UpdateMyProfileCommand(current_password="secret", new_password="newsecret1"),
        )


def test_password_requires_current() -> None:
    handler = UpdateMyProfileHandler(
        users=_Users(),
        identities=_Identities(),
        passwords=_Passwords(),
        uow=_Uow(),
    )
    with pytest.raises(InvalidCredentialsError):
        handler.handle(_ctx(), UpdateMyProfileCommand(new_password="newsecret1"))


def test_password_wrong_current() -> None:
    handler = UpdateMyProfileHandler(
        users=_Users(),
        identities=_Identities(),
        passwords=_Passwords(),
        uow=_Uow(),
    )
    with pytest.raises(InvalidCredentialsError):
        handler.handle(
            _ctx(),
            UpdateMyProfileCommand(current_password="nope", new_password="newsecret1"),
        )


def test_password_updates_when_allowed() -> None:
    users = _Users()
    handler = UpdateMyProfileHandler(
        users=users,
        identities=_Identities(),
        passwords=_Passwords(),
        uow=_Uow(),
    )
    handler.handle(
        _ctx(),
        UpdateMyProfileCommand(current_password="secret", new_password="newsecret1"),
    )
    assert users.last_request is not None
    assert users.last_request.password_hash == "hash:newsecret1"


def test_cognito_rejects_password_change() -> None:
    handler = UpdateMyProfileHandler(
        users=_Users(),
        identities=_Identities(frozenset({"cognito"})),
        passwords=_Passwords(),
        uow=_Uow(),
    )
    with pytest.raises(PasswordChangeNotAllowedError):
        handler.handle(
            _ctx(),
            UpdateMyProfileCommand(current_password="secret", new_password="newsecret1"),
        )
