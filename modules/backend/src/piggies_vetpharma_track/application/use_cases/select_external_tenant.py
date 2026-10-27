"""Turn a tenant-choice ticket into the owned session for the chosen tenant."""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.external_identity_repository import (
    ExternalIdentityConflictError,
    ExternalIdentityRepository,
    NewExternalIdentity,
)
from piggies_vetpharma_track.application.ports.session_store import SessionStore
from piggies_vetpharma_track.application.ports.tenant_selection_token import (
    TenantChoice,
    TenantSelection,
    TenantSelectionTokenService,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.tenant_user_repository import TenantUserRepository
from piggies_vetpharma_track.application.ports.token_service import AccessTokenService
from piggies_vetpharma_track.application.ports.user_auth_repository import AuthenticatedUserRecord
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, IssuedAccessToken
from piggies_vetpharma_track.domain.identity.errors import (
    ExternalLoginRejectedError,
    InvalidTokenError,
    TokenExpiredError,
)
from piggies_vetpharma_track.domain.identity.external_login import normalize_email
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import PROOF_OAUTH, PROOF_PASSWORD


@dataclass(frozen=True, slots=True)
class SelectExternalTenantCommand:
    """The ticket from the proof plus the tenant the person picked."""

    selection_token: str
    tenant_slug: str


class SelectExternalTenantHandler:  # pylint: disable=too-many-instance-attributes
    """Issue a session only for a tenant named on the ticket and still eligible."""

    def __init__(
        self,
        *,
        identities: ExternalIdentityRepository,
        users: TenantUserRepository,
        tokens: AccessTokenService,
        selection_tokens: TenantSelectionTokenService,
        settings: TenantSettingsRepository,
        sessions: SessionStore,
        jwt_expire_minutes: int,
        session_max_concurrent: int,
    ) -> None:
        self._identities = identities
        self._users = users
        self._tokens = tokens
        self._selection_tokens = selection_tokens
        self._settings = settings
        self._sessions = sessions
        self._jwt_expire_minutes = jwt_expire_minutes
        self._session_max_concurrent = session_max_concurrent

    def handle(self, command: SelectExternalTenantCommand) -> IssuedAccessToken:
        """Re-check the proof, link a social account on first entry, then issue the JWT."""
        try:
            selection = self._selection_tokens.read(command.selection_token)
        except (InvalidTokenError, TokenExpiredError) as exc:
            raise ExternalLoginRejectedError("bad_selection") from exc
        slug = command.tenant_slug.strip()
        choice = next((item for item in selection.tenants if item.slug == slug), None)
        if choice is None:
            raise ExternalLoginRejectedError("tenant_mismatch")
        if selection.proof == PROOF_PASSWORD:
            user = self._password_user(selection, choice)
        elif selection.proof == PROOF_OAUTH:
            user = self._oauth_user(selection, choice)
        else:
            raise ExternalLoginRejectedError("bad_selection")
        self._adopt_profile_name(selection, user)
        return self._issue(user)

    def _password_user(self, selection: TenantSelection, choice: TenantChoice) -> AuthenticatedUserRecord:
        user = self._identities.find_by_tenant_slug_and_email(
            tenant_slug=choice.slug,
            email=selection.email,
        )
        if user is None or user.user_id != choice.user_id or not user.is_tenant_active:
            raise ExternalLoginRejectedError("unknown_user")
        if normalize_email(user.email) != normalize_email(selection.email):
            raise ExternalLoginRejectedError("unknown_user")
        return user

    def _oauth_user(self, selection: TenantSelection, choice: TenantChoice) -> AuthenticatedUserRecord:
        bound = self._identities.list_bound_accounts(
            provider=selection.provider,
            issuer=selection.issuer,
            subject=selection.subject,
        )
        match = next((item for item in bound if item.tenant_slug == choice.slug), None)
        if match is not None:
            if match.user.user_id != choice.user_id or not match.user.is_tenant_active:
                raise ExternalLoginRejectedError("unknown_user")
            return match.user
        return self._link_email_match(selection, choice)

    def _link_email_match(self, selection: TenantSelection, choice: TenantChoice) -> AuthenticatedUserRecord:
        user = self._identities.find_by_tenant_slug_and_email(
            tenant_slug=choice.slug,
            email=selection.email,
        )
        if user is None or user.user_id != choice.user_id or not user.is_tenant_active:
            raise ExternalLoginRejectedError("unknown_user")
        existing = self._identities.user_provider_subject(
            tenant_id=user.tenant_id,
            user_id=user.user_id,
            provider=selection.provider,
        )
        if existing not in (None, selection.subject):
            raise ExternalLoginRejectedError("subject_taken")
        if existing is None:
            self._link(selection, user)
        return user

    def _link(self, selection: TenantSelection, user: AuthenticatedUserRecord) -> None:
        try:
            self._identities.link(
                NewExternalIdentity(
                    tenant_id=user.tenant_id,
                    user_id=user.user_id,
                    provider=selection.provider,
                    issuer=selection.issuer,
                    subject=selection.subject,
                    email_at_link=normalize_email(selection.email),
                ),
            )
        except ExternalIdentityConflictError as exc:
            raise ExternalLoginRejectedError("link_conflict") from exc

    def _adopt_profile_name(self, selection: TenantSelection, user: AuthenticatedUserRecord) -> None:
        if not selection.profile_name:
            return
        self._users.adopt_idp_display_name(
            tenant_id=user.tenant_id,
            user_id=user.user_id,
            display_name=selection.profile_name,
        )

    def _issue(self, record: AuthenticatedUserRecord) -> IssuedAccessToken:
        context = AuthContext(
            tenant_id=record.tenant_id,
            user_id=record.user_id,
            email=record.email,
            role_codes=record.role_codes,
            site_role_grants=record.site_role_grants,
        )
        tenant_settings = self._settings.get(tenant_id=record.tenant_id)
        idle = min(tenant_settings.session_idle_timeout_minutes, self._jwt_expire_minutes)
        issued = self._tokens.issue(context, idle_timeout_minutes=idle)
        if issued.jti is not None:
            self._sessions.create(
                tenant_id=record.tenant_id,
                user_id=record.user_id,
                jti=issued.jti,
                idle_seconds=idle * 60,
                absolute_seconds=self._jwt_expire_minutes * 60,
                max_concurrent=self._session_max_concurrent,
            )
        return issued
