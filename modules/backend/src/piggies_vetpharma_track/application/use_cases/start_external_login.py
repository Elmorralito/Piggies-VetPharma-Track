"""Decide whether a provider authorize redirect is allowed."""

from __future__ import annotations

import re
from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.oauth_client import AuthorizationUrlBuilder, OAuthClientConfig
from piggies_vetpharma_track.domain.identity.errors import OAuthProviderDisabledError
from piggies_vetpharma_track.domain.identity.external_login import DIRECT_OAUTH_PROVIDERS

_PKCE_RE = re.compile(r"^[A-Za-z0-9\-._~]{43,128}$")
_STATE_RE = re.compile(r"^[A-Za-z0-9\-._~]{32,128}$")


@dataclass(frozen=True, slots=True)
class StartExternalLoginCommand:
    """Browser transaction values. The tenant is chosen here and stored by the BFF, not the IdP."""

    provider: str
    redirect_uri: str
    state: str
    nonce: str
    code_challenge: str


class StartExternalLoginHandler:
    """Build an authorize URL only when the provider is fully configured."""

    def __init__(
        self,
        *,
        providers: dict[str, OAuthClientConfig],
        urls: AuthorizationUrlBuilder,
    ) -> None:
        self._providers = providers
        self._urls = urls

    def handle(self, command: StartExternalLoginCommand) -> str:
        """Return the authorize URL, or raise when the provider is disabled or the redirect is not allowed."""
        if command.provider not in DIRECT_OAUTH_PROVIDERS:
            raise OAuthProviderDisabledError()
        config = self._providers.get(command.provider)
        if config is None:
            raise OAuthProviderDisabledError()
        if command.redirect_uri not in config.redirect_uris:
            raise OAuthProviderDisabledError()
        if _STATE_RE.fullmatch(command.state) is None or _STATE_RE.fullmatch(command.nonce) is None:
            raise OAuthProviderDisabledError()
        if _PKCE_RE.fullmatch(command.code_challenge) is None:
            raise OAuthProviderDisabledError()
        url = self._urls.build(
            provider=command.provider,
            client_id=config.client_id,
            redirect_uri=command.redirect_uri,
            state=command.state,
            nonce=command.nonce,
            code_challenge=command.code_challenge,
        )
        if "client_secret" in url:
            raise OAuthProviderDisabledError()
        return url
