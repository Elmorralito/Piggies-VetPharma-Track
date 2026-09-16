"""Issue a signed access token after verifying owned credentials (FR-1.2)."""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.token_service import AccessTokenService
from piggies_vetpharma_track.application.ports.user_auth_repository import UserAuthRepository
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, IssuedAccessToken
from piggies_vetpharma_track.domain.identity.errors import InvalidCredentialsError

# Precomputed Argon2id hash of a constant so unknown-user logins pay verify cost.
_TIMING_PAD_HASH = "$argon2id$v=19$m=65536,t=3,p=4$ExPRJouWxWgwGj1IXfpyMA$1TakAgc8FAhRj++Lx2FCmqB9wCiLbs9aW5xjZI05nLo"


@dataclass(frozen=True, slots=True)
class IssueAccessTokenCommand:
    """Login command: tenant slug + email + password (no external IdP)."""

    tenant_slug: str
    email: str
    password: str


class IssueAccessTokenHandler:
    """Authenticate against local credentials and issue a signed JWT."""

    def __init__(
        self,
        *,
        users: UserAuthRepository,
        passwords: PasswordHasher,
        tokens: AccessTokenService,
    ) -> None:
        self._users = users
        self._passwords = passwords
        self._tokens = tokens

    def handle(self, command: IssueAccessTokenCommand) -> IssuedAccessToken:
        """Verify credentials and return an issued access token.

        Always raise the same InvalidCredentialsError for unknown user,
        inactive tenant, or bad password so callers cannot enumerate accounts.
        Unknown-user paths still run Argon2 verify against a dummy hash to
        equalize timing with the known-user path.
        """
        record = self._users.find_by_tenant_slug_and_email(
            tenant_slug=command.tenant_slug.strip(),
            email=command.email.strip(),
        )
        if record is None or not record.is_tenant_active:
            self._passwords.verify(command.password, _TIMING_PAD_HASH)
            raise InvalidCredentialsError()
        if not self._passwords.verify(command.password, record.password_hash):
            raise InvalidCredentialsError()

        context = AuthContext(
            tenant_id=record.tenant_id,
            user_id=record.user_id,
            email=record.email,
            role_codes=record.role_codes,
            site_role_grants=record.site_role_grants,
        )
        return self._tokens.issue(context)
