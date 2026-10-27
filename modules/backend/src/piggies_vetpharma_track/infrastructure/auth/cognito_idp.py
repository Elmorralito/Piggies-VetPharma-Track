"""Cognito app-client calls (password + authorization-code) without IAM.

InitiateAuth / RespondToAuthChallenge use ClientId + SECRET_HASH.
Token endpoint uses HTTP Basic with the confidential client secret.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from piggies_vetpharma_track.domain.identity.errors import ExternalLoginRejectedError


@dataclass(frozen=True, slots=True)
class CognitoPasswordResult:
    """Successful password (or MFA) proof."""

    id_token: str


@dataclass(frozen=True, slots=True)
class CognitoMfaChallenge:
    """SOFTWARE_TOKEN_MFA (or SMS) challenge after password."""

    session: str
    challenge_name: str
    username: str


class CognitoIdpClient:
    """Thin Cognito Identity Provider + Hosted UI token client."""

    def __init__(
        self,
        *,
        region: str,
        client_id: str,
        client_secret: str,
        hosted_ui_base_url: str,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._region = region
        self._client_id = client_id
        self._client_secret = client_secret
        self._hosted_ui = hosted_ui_base_url.rstrip("/")
        self._idp = f"https://cognito-idp.{region}.amazonaws.com/"
        self._timeout = timeout_seconds

    def secret_hash(self, username: str) -> str:
        """HMAC_SHA256(client_secret, username + client_id), base64."""
        digest = hmac.new(
            self._client_secret.encode("utf-8"),
            f"{username}{self._client_id}".encode(),
            hashlib.sha256,
        ).digest()
        return base64.b64encode(digest).decode("ascii")

    def initiate_password(self, *, username: str, password: str) -> CognitoPasswordResult | CognitoMfaChallenge:
        """USER_PASSWORD_AUTH. May return an MFA challenge instead of tokens."""
        body = {
            "AuthFlow": "USER_PASSWORD_AUTH",
            "ClientId": self._client_id,
            "AuthParameters": {
                "USERNAME": username,
                "PASSWORD": password,
                "SECRET_HASH": self.secret_hash(username),
            },
        }
        data = self._idp_call("AWSCognitoIdentityProviderService.InitiateAuth", body)
        return self._auth_outcome(data, username=username)

    def respond_mfa(
        self,
        *,
        username: str,
        session: str,
        code: str,
        challenge_name: str = "SOFTWARE_TOKEN_MFA",
    ) -> CognitoPasswordResult:
        """Complete SOFTWARE_TOKEN_MFA (or SMS_MFA) after initiate_password."""
        responses: dict[str, str] = {
            "USERNAME": username,
            "SECRET_HASH": self.secret_hash(username),
        }
        if challenge_name == "SMS_MFA":
            responses["SMS_MFA_CODE"] = code
        else:
            responses["SOFTWARE_TOKEN_MFA_CODE"] = code
        body = {
            "ClientId": self._client_id,
            "ChallengeName": challenge_name,
            "Session": session,
            "ChallengeResponses": responses,
        }
        data = self._idp_call("AWSCognitoIdentityProviderService.RespondToAuthChallenge", body)
        outcome = self._auth_outcome(data, username=username)
        if isinstance(outcome, CognitoMfaChallenge):
            raise ExternalLoginRejectedError("mfa_failed")
        return outcome

    def exchange_authorization_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str,
    ) -> str:
        """OAuth2 code → IdToken. Returns the ID token string."""
        basic = base64.b64encode(f"{self._client_id}:{self._client_secret}".encode()).decode("ascii")
        form = urlencode(
            {
                "grant_type": "authorization_code",
                "client_id": self._client_id,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            }
        )
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(
                f"{self._hosted_ui}/oauth2/token",
                content=form,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Authorization": f"Basic {basic}",
                },
            )
        if response.status_code >= 400:
            raise ExternalLoginRejectedError("token_exchange_failed")
        payload = response.json()
        id_token = payload.get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise ExternalLoginRejectedError("token_exchange_failed")
        return id_token

    def authorization_url(
        self,
        *,
        redirect_uri: str,
        state: str,
        code_challenge: str,
        identity_provider: str | None = None,
        lang: str | None = None,
        login_hint: str | None = None,
    ) -> str:
        """Build Hosted UI / Managed Login authorize URL (PKCE)."""
        params: dict[str, str] = {
            "client_id": self._client_id,
            "response_type": "code",
            "scope": "openid email profile",
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        if identity_provider:
            params["identity_provider"] = identity_provider
        if lang:
            params["lang"] = lang
        if login_hint:
            params["login_hint"] = login_hint
        return f"{self._hosted_ui}/oauth2/authorize?{urlencode(params)}"

    def _auth_outcome(
        self,
        data: dict[str, Any],
        *,
        username: str,
    ) -> CognitoPasswordResult | CognitoMfaChallenge:
        auth = data.get("AuthenticationResult")
        if isinstance(auth, dict):
            id_token = auth.get("IdToken")
            if isinstance(id_token, str) and id_token:
                return CognitoPasswordResult(id_token=id_token)
        challenge = data.get("ChallengeName")
        session = data.get("Session")
        if (
            isinstance(challenge, str)
            and isinstance(session, str)
            and challenge
            in {
                "SOFTWARE_TOKEN_MFA",
                "SMS_MFA",
            }
        ):
            return CognitoMfaChallenge(session=session, challenge_name=challenge, username=username)
        raise ExternalLoginRejectedError("invalid_credentials")

    def _idp_call(self, target: str, body: dict[str, Any]) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(
                self._idp,
                json=body,
                headers={
                    "Content-Type": "application/x-amz-json-1.1",
                    "X-Amz-Target": target,
                },
            )
        try:
            data = response.json()
        except Exception as exc:
            raise ExternalLoginRejectedError("cognito_unavailable") from exc
        if response.status_code >= 400:
            # Uniform reject — do not leak Cognito error codes to clients.
            raise ExternalLoginRejectedError("invalid_credentials")
        if not isinstance(data, dict):
            raise ExternalLoginRejectedError("cognito_unavailable")
        return data


def region_from_cognito_issuer(issuer: str) -> str:
    """https://cognito-idp.us-east-2.amazonaws.com/pool → us-east-2."""
    # cognito-idp.<region>.amazonaws.com
    host = issuer.strip().removeprefix("https://").split("/", 1)[0]
    parts = host.split(".")
    if len(parts) >= 3 and parts[0] == "cognito-idp":
        return parts[1]
    return "us-east-2"
