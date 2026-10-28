"""Self-service profile: display name for everyone; local password when not social."""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.external_identity_repository import (
    ExternalIdentityRepository,
)
from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.tenant_user_repository import (
    TenantUserRecord,
    TenantUserRepository,
    UpdateOwnProfileRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import (
    InvalidCredentialsError,
    PasswordChangeNotAllowedError,
)
from piggies_vetpharma_track.domain.identity.external_login import (
    COGNITO_PROVIDER,
    DIRECT_OAUTH_PROVIDERS,
)

# Local password changes apply only to direct email/password memberships.
# Cognito (incl. Hosted UI federation) and direct Google/GitHub manage credentials elsewhere.
_EXTERNAL_PASSWORD_OWNERS: frozenset[str] = DIRECT_OAUTH_PROVIDERS | {COGNITO_PROVIDER}


def password_changeable(providers: frozenset[str]) -> bool:
    """False when Cognito or direct Google/GitHub is linked to this membership."""
    return not bool(providers & _EXTERNAL_PASSWORD_OWNERS)


@dataclass(frozen=True, slots=True)
class MyProfileView:
    """Profile fields for the signed-in user."""

    email: str
    display_name: str
    display_name_provisional: bool
    password_changeable: bool
    linked_providers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class UpdateMyProfileCommand:
    """Optional fields; at least one must be set by the HTTP layer."""

    display_name: str | None = None
    current_password: str | None = None
    new_password: str | None = None


class UpdateMyProfileHandler:
    """Any authenticated membership may update their own profile."""

    def __init__(
        self,
        *,
        users: TenantUserRepository,
        identities: ExternalIdentityRepository,
        passwords: PasswordHasher,
        uow: UnitOfWork,
    ) -> None:
        self._users = users
        self._identities = identities
        self._passwords = passwords
        self._uow = uow

    def load(self, context: AuthContext) -> MyProfileView:
        """Return the caller's profile and whether local password changes are allowed."""
        record = self._users.get_user(tenant_id=context.tenant_id, user_id=context.user_id)
        providers = self._identities.list_providers_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        return MyProfileView(
            email=record.email,
            display_name=record.display_name,
            display_name_provisional=record.display_name_provisional,
            password_changeable=password_changeable(providers),
            linked_providers=tuple(sorted(providers)),
        )

    def handle(self, context: AuthContext, command: UpdateMyProfileCommand) -> TenantUserRecord:
        """Update display name and/or local password (social accounts cannot set a password)."""
        providers = self._identities.list_providers_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        can_password = password_changeable(providers)
        password_hash: str | None = None
        if command.new_password is not None:
            if not can_password:
                raise PasswordChangeNotAllowedError(
                    details={"linked_providers": sorted(providers & _EXTERNAL_PASSWORD_OWNERS)},
                )
            if not command.current_password:
                raise InvalidCredentialsError("Current password is required")
            stored = self._users.get_password_hash(
                tenant_id=context.tenant_id,
                user_id=context.user_id,
            )
            if not self._passwords.verify(command.current_password, stored):
                raise InvalidCredentialsError("Current password is incorrect")
            password_hash = self._passwords.hash(command.new_password)

        try:
            record = self._users.update_own_profile(
                tenant_id=context.tenant_id,
                user_id=context.user_id,
                request=UpdateOwnProfileRequest(
                    display_name=command.display_name,
                    password_hash=password_hash,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return record
