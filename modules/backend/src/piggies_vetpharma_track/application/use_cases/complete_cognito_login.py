"""Prove a Cognito identity and return a tenant-choice ticket.

Same shape as Google/GitHub completion: no session until tenant select.
Stores provider=cognito with the Cognito ``sub`` (covers password + federation).
"""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.external_identity_repository import (
    BoundExternalAccount,
    EmailAccount,
    ExternalIdentityRepository,
)
from piggies_vetpharma_track.application.ports.tenant_selection_token import (
    TenantChoice,
    TenantSelectionTokenService,
)
from piggies_vetpharma_track.application.use_cases.complete_external_login import (
    ExternalLoginSelection,
)
from piggies_vetpharma_track.domain.identity.errors import (
    ExternalLoginRejectedError,
    OAuthProviderDisabledError,
)
from piggies_vetpharma_track.domain.identity.external_login import COGNITO_PROVIDER
from piggies_vetpharma_track.infrastructure.auth.cognito_jwt import CognitoIdTokenVerifier
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import PROOF_OAUTH


@dataclass(frozen=True, slots=True)
class CompleteCognitoLoginCommand:
    """ID token from Cognito (Envoy OIDC session or Hosted UI code exchange)."""

    id_token: str


class CompleteCognitoLoginHandler:
    """Return a choice ticket. Unknown identities get an empty tenant list for access requests."""

    def __init__(
        self,
        *,
        verifier: CognitoIdTokenVerifier | None,
        identities: ExternalIdentityRepository,
        selection_tokens: TenantSelectionTokenService,
    ) -> None:
        self._verifier = verifier
        self._identities = identities
        self._selection_tokens = selection_tokens

    def handle(self, command: CompleteCognitoLoginCommand) -> ExternalLoginSelection:
        """Verify the Cognito ID token and name every tenant this proof may enter."""
        if self._verifier is None:
            raise OAuthProviderDisabledError()
        identity = self._verifier.verify(command.id_token)
        bound = self._identities.list_bound_accounts(
            provider=COGNITO_PROVIDER,
            issuer=identity.issuer,
            subject=identity.subject,
        )
        by_email = self._identities.list_email_accounts(
            email=identity.email,
            provider=COGNITO_PROVIDER,
        )
        accounts = _eligible(bound, by_email, identity.subject)
        if not accounts:
            reason = _empty_reason(bound, by_email, identity.subject)
            # Unknown identities get an empty choice ticket so they can request access.
            if reason != "unknown_user":
                raise ExternalLoginRejectedError(reason)
        choices = tuple(
            TenantChoice(slug=item.tenant_slug, name=item.tenant_name, user_id=item.user.user_id) for item in accounts
        )
        return ExternalLoginSelection(
            selection_token=self._selection_tokens.issue(
                proof=PROOF_OAUTH,
                email=identity.email,
                tenants=choices,
                provider=COGNITO_PROVIDER,
                issuer=identity.issuer,
                subject=identity.subject,
                profile_name=identity.profile_name,
            ),
            tenants=choices,
        )


def _eligible(
    bound: tuple[BoundExternalAccount, ...],
    by_email: tuple[EmailAccount, ...],
    subject: str,
) -> tuple[BoundExternalAccount, ...]:
    chosen: dict[str, BoundExternalAccount] = {item.tenant_slug: item for item in bound if item.user.is_tenant_active}
    for account in by_email:
        if account.tenant_slug in chosen or not account.user.is_tenant_active:
            continue
        if account.provider_subject not in (None, subject):
            continue
        chosen[account.tenant_slug] = BoundExternalAccount(
            user=account.user,
            tenant_slug=account.tenant_slug,
            tenant_name=account.tenant_name,
        )
    return tuple(sorted(chosen.values(), key=lambda item: item.tenant_slug))


def _empty_reason(
    bound: tuple[BoundExternalAccount, ...],
    by_email: tuple[EmailAccount, ...],
    subject: str,
) -> str:
    if any(account.provider_subject not in (None, subject) for account in by_email):
        return "subject_taken"
    if bound or by_email:
        return "inactive_tenant"
    return "unknown_user"
