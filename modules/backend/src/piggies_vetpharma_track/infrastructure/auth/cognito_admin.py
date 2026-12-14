"""Cognito admin API for platform invite/offboard (least-privilege principal).

Uses IAM credentials for AdminCreateUser / AdminDisableUser /
AdminUserGlobalSignOut — never the app-client secret. Intended for the outbox
worker, not the public API role. App code further limits AdminCreateUser to
allowlisted tenant slugs (``COGNITO_INVITE_TENANT_SLUGS``).
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any, Protocol

from piggies_vetpharma_track.infrastructure.auth.cognito_idp import region_from_cognito_issuer

logger = logging.getLogger(__name__)


def _email_fingerprint(email: str) -> str:
    """Stable non-reversible log token (avoid raw PII in logs)."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:12]


class CognitoAdminPort(Protocol):
    """Platform Cognito admin operations."""

    def invite_user_by_email(self, *, email: str) -> None:
        """AdminCreateUser (email delivery). Idempotent when the user already exists."""

    def disable_user_by_email(self, *, email: str) -> None:
        """Resolve Cognito username(s) for email, disable, and global sign-out."""


class NullCognitoAdmin:
    """No-op when the invite/offboard principal is not configured."""

    def invite_user_by_email(self, *, email: str) -> None:
        logger.info(
            "cognito admin disabled; skip invite email_fp=%s",
            _email_fingerprint(email),
        )

    def disable_user_by_email(self, *, email: str) -> None:
        logger.info(
            "cognito admin disabled; skip offboard email_fp=%s",
            _email_fingerprint(email),
        )


class CognitoAdminClient:
    """boto3 wrapper scoped to one user pool."""

    def __init__(
        self,
        *,
        user_pool_id: str,
        region: str,
        access_key_id: str = "",
        secret_access_key: str = "",
    ) -> None:
        import boto3  # type: ignore[import-untyped]  # local import keeps API light when unused

        kwargs: dict[str, Any] = {"region_name": region}
        if access_key_id.strip() and secret_access_key.strip():
            kwargs["aws_access_key_id"] = access_key_id.strip()
            kwargs["aws_secret_access_key"] = secret_access_key.strip()
        self._client = boto3.client("cognito-idp", **kwargs)
        self._user_pool_id = user_pool_id.strip()

    def invite_user_by_email(self, *, email: str) -> None:
        """Create a Cognito user and send the invite email (idempotent)."""
        cleaned = email.strip()
        if not cleaned:
            return
        if '"' in cleaned or "\\" in cleaned:
            msg = "email contains characters unsafe for Cognito"
            raise ValueError(msg)
        try:
            self._client.admin_create_user(
                UserPoolId=self._user_pool_id,
                Username=cleaned,
                UserAttributes=[
                    {"Name": "email", "Value": cleaned},
                    {"Name": "email_verified", "Value": "true"},
                ],
                DesiredDeliveryMediums=["EMAIL"],
            )
        except self._client.exceptions.UsernameExistsException:
            logger.info(
                "cognito user already exists; invite treated as done email_fp=%s",
                _email_fingerprint(cleaned),
            )
            return
        logger.info("cognito AdminCreateUser ok email_fp=%s", _email_fingerprint(cleaned))

    def disable_user_by_email(self, *, email: str) -> None:
        """Disable + global sign-out for every Cognito user matching the email."""
        cleaned = email.strip()
        if not cleaned:
            return
        usernames = self._usernames_for_email(cleaned)
        if not usernames:
            logger.info(
                "cognito no users for email_fp=%s; treating as already offboarded",
                _email_fingerprint(cleaned),
            )
            return
        for username in usernames:
            self._disable_and_sign_out(username)

    def _usernames_for_email(self, email: str) -> list[str]:
        if '"' in email or "\\" in email:
            msg = "email contains characters unsafe for Cognito filter"
            raise ValueError(msg)
        found: list[str] = []
        # Native pools often use email as Username.
        try:
            native = self._client.admin_get_user(UserPoolId=self._user_pool_id, Username=email)
            name = native.get("Username")
            if isinstance(name, str) and name.strip():
                found.append(name.strip())
        except self._client.exceptions.UserNotFoundException:
            pass

        # Federated users: Username is IdP-prefixed; filter by email attribute.
        try:
            pagination_token: str | None = None
            while True:
                kwargs: dict[str, Any] = {
                    "UserPoolId": self._user_pool_id,
                    "Filter": f'email = "{email}"',
                    "Limit": 60,
                }
                if pagination_token:
                    kwargs["PaginationToken"] = pagination_token
                page = self._client.list_users(**kwargs)
                for user in page.get("Users") or []:
                    name = user.get("Username")
                    if isinstance(name, str) and name.strip() and name.strip() not in found:
                        found.append(name.strip())
                pagination_token = page.get("PaginationToken")
                if not pagination_token:
                    break
        except Exception:
            logger.exception(
                "cognito ListUsers failed email_fp=%s",
                _email_fingerprint(email),
            )
            raise
        return found

    def _disable_and_sign_out(self, username: str) -> None:
        try:
            self._client.admin_disable_user(UserPoolId=self._user_pool_id, Username=username)
        except self._client.exceptions.UserNotFoundException:
            logger.info("cognito user already absent during disable")
            return
        try:
            self._client.admin_user_global_sign_out(
                UserPoolId=self._user_pool_id,
                Username=username,
            )
        except self._client.exceptions.UserNotFoundException:
            pass
        except Exception:
            # Disable already applied; sign-out failure must not ACK as success without retry.
            logger.exception("cognito AdminUserGlobalSignOut failed")
            raise
        logger.info("cognito disable+global_sign_out ok")


def build_cognito_admin(
    *,
    issuer_url: str,
    user_pool_id: str,
    access_key_id: str = "",
    secret_access_key: str = "",
) -> CognitoAdminPort:
    """Return a live client when pool id is set; otherwise a null sink."""
    pool = user_pool_id.strip()
    if not pool:
        return NullCognitoAdmin()
    region = region_from_cognito_issuer(issuer_url) if issuer_url.strip() else _region_from_pool(pool)
    return CognitoAdminClient(
        user_pool_id=pool,
        region=region,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
    )


def _region_from_pool(user_pool_id: str) -> str:
    # Pool ids look like <region>_<pool-suffix>, e.g. us-east-2_<pool-suffix>
    prefix = user_pool_id.split("_", 1)[0]
    return prefix if prefix else "us-east-2"
