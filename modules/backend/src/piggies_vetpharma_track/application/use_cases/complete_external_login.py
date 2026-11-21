"""Prove a Google or GitHub account and return a tenant-choice ticket.

Linking and the session both wait until the person picks a tenant.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.external_identity_repository import (
    BoundExternalAccount,
    EmailAccount,
    ExternalIdentityRepository,
)
from piggies_vetpharma_track.application.ports.oauth_client import (
    OAuthClientConfig,
    OAuthIdentityVerifier,
    OAuthVerificationError,
    RedeemOAuthCodeCommand,
    VerifiedExternalIdentity,
)
from piggies_vetpharma_track.application.ports.tenant_selection_token import (
    TenantChoice,
    TenantSelectionTokenService,
)
from piggies_vetpharma_track.domain.identity.errors import (
    ExternalLoginRejectedError,
    OAuthProviderDisabledError,
)
from piggies_vetpharma_track.domain.identity.external_login import (
    DIRECT_OAUTH_PROVIDERS,
    canonical_issuer,
    is_github_private_email,
    normalize_email,
)
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import PROOF_OAUTH

_PKCE_RE = re.compile(r"^[A-Za-z0-9\-._~]{43,128}$")


@dataclass(frozen=True, slots=True)
class ExternalLoginSelection:
    """The person must pick a tenant. This is not a session."""

    selection_token: str
    tenants: tuple[TenantChoice, ...]


@dataclass(frozen=True, slots=True)
class CompleteExternalLoginCommand:
    """Callback proof. The tenant is chosen after this proof, not before it."""

    provider: str
    tenant_slug: str
    redirect_uri: str
    code: str
    code_verifier: str
    nonce: str


class CompleteExternalLoginHandler:
    """Return a choice ticket. Unknown identities get an empty tenant list for access requests."""

    def __init__(
        self,
        *,
        providers: dict[str, OAuthClientConfig],
        identities: ExternalIdentityRepository,
        verifier: OAuthIdentityVerifier,
        selection_tokens: TenantSelectionTokenService,
    ) -> None:
        self._providers = providers
        self._identities = identities
        self._verifier = verifier
        self._selection_tokens = selection_tokens

    def handle(self, command: CompleteExternalLoginCommand) -> ExternalLoginSelection:
        """Redeem the code and name every tenant this proof may enter."""
        self._require_config(command)
        if _PKCE_RE.fullmatch(command.code_verifier) is None or not command.nonce.strip():
            raise ExternalLoginRejectedError("bad_challenge")
        identity = self._redeem(command)
        issuer = canonical_issuer(command.provider, identity.issuer)
        if issuer is None or identity.provider != command.provider:
            raise ExternalLoginRejectedError("bad_issuer")
        email = normalize_email(identity.email)
        if is_github_private_email(email) or not email or "@" not in email:
            raise ExternalLoginRejectedError("private_email")
        if not identity.subject.strip():
            raise ExternalLoginRejectedError("bad_token")

        bound = self._identities.list_bound_accounts(
            provider=command.provider,
            issuer=issuer,
            subject=identity.subject,
        )
        by_email = self._identities.list_email_accounts(email=email, provider=command.provider)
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
                email=email,
                tenants=choices,
                provider=command.provider,
                issuer=issuer,
                subject=identity.subject,
            ),
            tenants=choices,
        )

    def _require_config(self, command: CompleteExternalLoginCommand) -> OAuthClientConfig:
        if command.provider not in DIRECT_OAUTH_PROVIDERS:
            raise OAuthProviderDisabledError()
        config = self._providers.get(command.provider)
        if config is None:
            raise OAuthProviderDisabledError()
        if command.redirect_uri not in config.redirect_uris:
            raise ExternalLoginRejectedError("redirect_rejected")
        return config

    def _redeem(self, command: CompleteExternalLoginCommand) -> VerifiedExternalIdentity:
        try:
            return self._verifier.redeem(
                RedeemOAuthCodeCommand(
                    provider=command.provider,
                    code=command.code,
                    code_verifier=command.code_verifier,
                    redirect_uri=command.redirect_uri,
                    nonce=command.nonce,
                ),
            )
        except OAuthVerificationError as exc:
            raise ExternalLoginRejectedError(exc.reason) from exc


def _eligible(
    bound: tuple[BoundExternalAccount, ...],
    by_email: tuple[EmailAccount, ...],
    subject: str,
) -> tuple[BoundExternalAccount, ...]:
    """Active links, plus active email matches that are not bound to someone else."""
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
    """Log reason only. The HTTP body stays Invalid credentials."""
    if any(account.provider_subject not in (None, subject) for account in by_email):
        return "subject_taken"
    if bound or by_email:
        return "inactive_tenant"
    return "unknown_user"
