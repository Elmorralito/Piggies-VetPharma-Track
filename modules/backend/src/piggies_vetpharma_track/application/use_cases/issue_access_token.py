"""Prove an email and password, then return a tenant-choice ticket (FR-1.2).

The ticket is not a session. The session is issued only after the person picks
one of the tenants whose password matched.
"""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.tenant_selection_token import (
    TenantChoice,
    TenantSelectionTokenService,
)
from piggies_vetpharma_track.application.ports.user_auth_repository import (
    TenantCredential,
    UserAuthRepository,
)
from piggies_vetpharma_track.domain.identity.errors import InvalidCredentialsError
from piggies_vetpharma_track.domain.identity.external_login import normalize_email
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import PROOF_PASSWORD

# Precomputed Argon2id hash of a constant so unknown-user logins pay verify cost.
_TIMING_PAD_HASH = "$argon2id$v=19$m=65536,t=3,p=4$ExPRJouWxWgwGj1IXfpyMA$1TakAgc8FAhRj++Lx2FCmqB9wCiLbs9aW5xjZI05nLo"


@dataclass(frozen=True, slots=True)
class IssueAccessTokenCommand:
    """Login command: email + password. The tenant is chosen after this proof."""

    email: str
    password: str


@dataclass(frozen=True, slots=True)
class PasswordLoginSelection:
    """Active tenants whose password matched. Not a session."""

    selection_token: str
    tenants: tuple[TenantChoice, ...]


class IssueAccessTokenHandler:
    """Check the password in every tenant, then issue a choice ticket."""

    def __init__(
        self,
        *,
        users: UserAuthRepository,
        passwords: PasswordHasher,
        selection_tokens: TenantSelectionTokenService,
    ) -> None:
        self._users = users
        self._passwords = passwords
        self._selection_tokens = selection_tokens

    def handle(self, command: IssueAccessTokenCommand) -> PasswordLoginSelection:
        """Return a ticket for active matches, or the same error for every failure.

        Unknown email, wrong password, and inactive-only matches all raise
        InvalidCredentialsError. Every stored hash is verified before returning.
        """
        email = normalize_email(command.email)
        matches = self._users.list_credentials_by_email(email=email)
        if not matches:
            self._passwords.verify(command.password, _TIMING_PAD_HASH)
            raise InvalidCredentialsError()
        eligible = self._eligible(command.password, matches)
        if not eligible:
            raise InvalidCredentialsError()
        choices = tuple(
            TenantChoice(slug=item.tenant_slug, name=item.tenant_name, user_id=item.user.user_id) for item in eligible
        )
        return PasswordLoginSelection(
            selection_token=self._selection_tokens.issue(proof=PROOF_PASSWORD, email=email, tenants=choices),
            tenants=choices,
        )

    def _eligible(self, password: str, matches: tuple[TenantCredential, ...]) -> tuple[TenantCredential, ...]:
        verified = tuple(item for item in matches if self._passwords.verify(password, item.user.password_hash))
        return tuple(item for item in verified if item.user.is_tenant_active)
