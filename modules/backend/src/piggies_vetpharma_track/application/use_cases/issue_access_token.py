"""Issue a signed access token after verifying owned credentials (FR-1.2)."""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.token_service import AccessTokenService
from piggies_vetpharma_track.application.ports.user_auth_repository import UserAuthRepository
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, IssuedAccessToken
from piggies_vetpharma_track.domain.identity.errors import InvalidCredentialsError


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
        """
        record = self._users.find_by_tenant_slug_and_email(
            tenant_slug=command.tenant_slug.strip(),
            email=command.email.strip(),
        )
        if record is None or not record.is_tenant_active:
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
