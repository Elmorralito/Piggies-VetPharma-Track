"""Runtime settings loaded from the environment (fail closed)."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

from papita.core import PlatformSettings
from papita.core.settings import Environment
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import NoDecode, SettingsConfigDict

_LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1"})
_COGNITO_CALLBACK_PATH = "/api/auth/cognito/callback"


_API_MAX_BODY_BYTES = 16 * 1_048_576
# Receipt PDFs and PO attachments are up to 10 MiB and travel base64-encoded (about 13.4 MiB).


class Settings(PlatformSettings):
    """Application configuration. Secrets come from the environment only.

    Rotate ``JWT_SECRET_KEY`` by updating the managed runtime secret and
    restarting (or calling :func:`clear_settings_cache`) — no code change.

    Environment variable names are unchanged by the papita.core adoption (no ``PAPITA_``
    prefix). ``.env`` is still read for local development.
    """

    model_config = SettingsConfigDict(
        **{
            **PlatformSettings.model_config,
            "env_prefix": "",
            "env_file": ".env",
            "env_file_encoding": "utf-8",
        },
    )

    # papita.core fields. Defaults reproduce the pre-adoption app.
    service_name: str = Field(default="piggies-vetpharma-track")
    max_body_bytes: int = Field(default=_API_MAX_BODY_BYTES, ge=1024, le=64 * 1_048_576)
    # Host names the API accepts when ENVIRONMENT is preprod or prod (B4). Required there; the
    # platform validator rejects an empty list or a wildcard at boot. NoDecode keeps pydantic-settings
    # from parsing the raw value as JSON, so both forms below reach the validator.
    allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)

    database_url: str = Field(
        default="postgresql+psycopg://piggies:piggies@localhost:5432/piggies",
        description="Local-dev default only; production must inject DATABASE_URL.",
    )
    jwt_secret_key: SecretStr
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(default=60, ge=1)
    jwt_issuer: str = "piggies-vetpharma-track"
    # Redis URL enables sliding idle sessions + revoke-on-deactivate. Blank = absolute JWT only
    # (membership is_active gate still kills deactivated JWTs).
    redis_url: str = ""
    # When true, refuse to boot without REDIS_URL (required for public/lab session enforcement).
    session_require_redis: bool = False
    # Cap concurrent live JWTs per user when Redis is enabled (1 = single active session).
    session_max_concurrent: int = Field(default=1, ge=1, le=50)
    # Cognito user pool for AdminCreateUser / AdminDisableUser (outbox worker / invite principal).
    cognito_user_pool_id: str = ""
    # Optional explicit IAM user keys; blank → default AWS credential chain (worker role).
    cognito_admin_access_key_id: str = ""
    cognito_admin_secret_access_key: SecretStr = SecretStr("")
    # Comma-separated tenant slugs allowed to enqueue Cognito AdminCreateUser invites.
    # Empty = never invite (disable). Public cutover: set to the admin tenant slug only.
    cognito_invite_tenant_slugs: str = ""

    # Scheduled scan intervals (seconds). Headroom target: duration ≤ 50% of interval.
    lot_expiry_scan_interval_seconds: int = Field(default=3600, ge=60)
    vfd_expiry_scan_interval_seconds: int = Field(default=3600, ge=60)
    reorder_policy_eval_interval_seconds: int = Field(default=86400, ge=60)

    # Hatchet cron expressions for #173/#174 (5- or 6-field). Defaults match interval semantics.
    lot_expiry_scan_cron: str = "0 * * * *"
    vfd_expiry_scan_cron: str = "5 * * * *"
    reorder_policy_eval_cron: str = "0 6 * * *"
    # Sub-minute (6-field). Shared Lite+misc-core: */15/*/30 still drove statement
    # timeouts, lease deadlines, and multi-second queue flushes under dual-env load.
    # */60 + CANCEL_NEWEST keeps invite/projection lag acceptable without pegging PG.
    outbox_relay_cron: str = "*/60 * * * * *"
    stock_projector_cron: str = "*/60 * * * * *"
    # Safety drain when API enqueue to Hatchet fails (legacy receiptExtract off).
    receipt_extract_reconcile_cron: str = "*/5 * * * *"

    # When true, API fire-and-forgets receipt extraction to Hatchet after queue_extraction
    # commits. Requires HATCHET_CLIENT_TOKEN (+ HOST_PORT). Reconcile cron covers miss.
    orchestrator_receipt_extract_enabled: bool = False
    # When true, Insights export/import job create enqueues to Hatchet heavy (#175).
    # Sync /export routes remain for clients that have not migrated.
    orchestrator_insights_jobs_enabled: bool = False
    # Slots for the heavy Hatchet worker (PDF/OCR + Insights jobs). Keep 1–2 so realtime stays safe.
    orchestrator_heavy_worker_slots: int = Field(default=1, ge=1, le=4)
    # Slots for the realtime Hatchet worker (scans + outbox/projector).
    orchestrator_realtime_worker_slots: int = Field(default=2, ge=1, le=8)

    # Social login stays off until client id, secret, and redirect allowlist are all set.
    google_oauth_client_id: str = ""
    google_oauth_client_secret: SecretStr = SecretStr("")
    google_oauth_redirect_uris: str = ""
    github_oauth_client_id: str = ""
    github_oauth_client_secret: SecretStr = SecretStr("")
    github_oauth_redirect_uris: str = ""

    # Cognito platform IdP (PR #132). Issuer + client id enable ID-token exchange.
    # Audience is the Cognito app client id.
    cognito_issuer_url: str = ""
    cognito_app_client_id: str = ""
    # Confidential client secret (password InitiateAuth SECRET_HASH + code exchange).
    cognito_app_client_secret: SecretStr = SecretStr("")
    # Hosted UI / Managed Login base, e.g. https://prefix.auth.region.amazoncognito.com
    cognito_hosted_ui_base_url: str = ""
    # Comma-separated callback allowlist for Hosted UI PKCE (defense in depth vs Cognito app client).
    cognito_oauth_redirect_uris: str = ""
    # When false, local password DB + LAN Google/GitHub apps are off; Cognito is IdP.
    # Piggies still renders the portal UI (locale / email-first / socials → Cognito).
    public_direct_auth: bool = True

    # Receipt PDF + PO attachment DocumentStore: sql (Postgres bytea) or s3 (object store + metadata only).
    document_store_backend: str = "sql"
    document_s3_bucket: str = ""
    document_s3_region: str = "us-east-2"
    # Blank = AWS default endpoint; set for S3-compatible LAN (MinIO/TrueNAS) later.
    document_s3_endpoint_url: str = ""
    document_s3_access_key_id: str = ""
    document_s3_secret_access_key: str = ""
    # Put-path only. Lab sets DOCUMENT_S3_COMPRESS=true (gzip body + SSE-S3 AES256).
    # Default false for local/tests. Gets always honor object ContentEncoding /
    # metadata, so flipping this does not break reads of previously stored objects.
    document_s3_compress: bool = False

    # Optional barely-ai-agent integration (Kev-0.8B :8009 and FinSentQwen-14B :8080).
    # Blank URLs bind null adapters so core operations never depend on AI availability.
    kev_base_url: str = ""
    kev_api_key: str = ""
    kev_timeout_seconds: float = Field(default=8.0, ge=1.0, le=60.0)
    finsentqwen_base_url: str = ""
    finsentqwen_api_key: str = ""
    finsentqwen_score_head_path: str = ""
    finsentqwen_timeout_seconds: float = Field(default=20.0, ge=1.0, le=90.0)
    ai_cache_ttl_seconds: int = Field(default=600, ge=30, le=3600)

    @field_validator("kev_base_url", "finsentqwen_base_url")
    @classmethod
    def require_http_ai_base_url(cls, value: str) -> str:
        """Reject non-http(s) schemes (e.g. file://) when an AI base URL is configured."""
        cleaned = value.strip()
        if not cleaned:
            return ""
        parsed = urlsplit(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            msg = "AI base URL must be an absolute http:// or https:// URL"
            raise ValueError(msg)
        return cleaned

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def parse_allowed_hosts(cls, value: object) -> object:
        """Accept a JSON list (``["a","b"]``) or a comma-separated string (``a,b``)."""
        if not isinstance(value, str):
            return value
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            return json.loads(text)
        return [item.strip() for item in text.split(",") if item.strip()]

    @field_validator("jwt_secret_key")
    @classmethod
    def require_strong_secret(cls, value: SecretStr) -> SecretStr:
        """Reject short secrets so misconfiguration fails closed.

        Uses the pre-adoption length rule rather than ``papita.core.require_secret``: that rule also
        rejects values that start with ``test``, which the CI and test secret does.
        """
        cleaned = value.get_secret_value().strip()
        if len(cleaned) < 32:
            msg = "JWT_SECRET_KEY must be at least 32 characters"
            raise ValueError(msg)
        return SecretStr(cleaned)

    @model_validator(mode="after")
    def oauth_providers_fail_closed(self) -> Settings:
        """A half-configured provider must not boot. All blank means the provider is disabled."""
        _require_complete_oauth(
            "Google",
            self.google_oauth_client_id,
            self.google_oauth_client_secret.get_secret_value(),
            self.google_oauth_redirect_uris,
        )
        _require_complete_oauth(
            "GitHub",
            self.github_oauth_client_id,
            self.github_oauth_client_secret.get_secret_value(),
            self.github_oauth_redirect_uris,
        )
        cognito_parts = (self.cognito_issuer_url.strip(), self.cognito_app_client_id.strip())
        if any(cognito_parts) and not all(cognito_parts):
            msg = "Cognito requires COGNITO_ISSUER_URL and COGNITO_APP_CLIENT_ID together"
            raise ValueError(msg)
        if self.cognito_issuer_url.strip() and not self.cognito_issuer_url.strip().startswith("https://cognito-idp."):
            msg = "COGNITO_ISSUER_URL must be a Cognito issuer URL"
            raise ValueError(msg)
        if self.cognito_app_client_secret.get_secret_value().strip() and not all(cognito_parts):
            msg = "COGNITO_APP_CLIENT_SECRET requires issuer and client id"
            raise ValueError(msg)
        for uri in parse_redirect_allowlist(self.cognito_oauth_redirect_uris):
            require_exact_redirect_uri("Cognito", uri)
            if urlsplit(uri).path != _COGNITO_CALLBACK_PATH:
                msg = f"Cognito redirect URI path must be {_COGNITO_CALLBACK_PATH}"
                raise ValueError(msg)
        backend = self.document_store_backend.strip().lower()
        if backend not in {"", "sql", "s3"}:
            msg = "DOCUMENT_STORE_BACKEND must be sql or s3"
            raise ValueError(msg)
        if backend == "s3":
            if not self.document_s3_bucket.strip():
                msg = "DOCUMENT_S3_BUCKET is required when DOCUMENT_STORE_BACKEND=s3"
                raise ValueError(msg)
            if not self.document_s3_region.strip():
                msg = "DOCUMENT_S3_REGION is required when DOCUMENT_STORE_BACKEND=s3"
                raise ValueError(msg)
            key_parts = (
                self.document_s3_access_key_id.strip(),
                self.document_s3_secret_access_key.strip(),
            )
            if any(key_parts) and not all(key_parts):
                msg = "DOCUMENT_S3_ACCESS_KEY_ID and DOCUMENT_S3_SECRET_ACCESS_KEY must be set together"
                raise ValueError(msg)
        if self.session_require_redis and not self.redis_url.strip():
            msg = "SESSION_REQUIRE_REDIS=true requires REDIS_URL"
            raise ValueError(msg)
        # Hardened environments share rate-limit state across replicas; without Redis the
        # limiter would fall back to per-pod buckets and the effective limit would multiply.
        if self.environment in {Environment.PREPROD, Environment.PROD} and not self.redis_url.strip():
            msg = "REDIS_URL is required when ENVIRONMENT is preprod or prod (shared rate limits)"
            raise ValueError(msg)
        return self

    def cognito_enabled(self) -> bool:
        """True when Cognito ID-token exchange is fully configured."""
        return bool(self.cognito_issuer_url.strip() and self.cognito_app_client_id.strip())

    def cognito_invite_allowed_slugs(self) -> frozenset[str]:
        """Tenant slugs that may trigger Cognito AdminCreateUser (empty = none)."""
        return frozenset(part.strip().lower() for part in self.cognito_invite_tenant_slugs.split(",") if part.strip())

    def cognito_password_enabled(self) -> bool:
        """True when password + code flows against Cognito are fully configured."""
        return bool(
            self.cognito_enabled()
            and self.cognito_app_client_secret.get_secret_value().strip()
            and self.cognito_hosted_ui_base_url.strip()
        )


def parse_redirect_allowlist(raw: str) -> tuple[str, ...]:
    """Split a comma-separated allowlist. Empty input is an empty tuple."""
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def require_exact_redirect_uri(label: str, uri: str) -> None:
    """Reject non-https (except localhost http) and URIs with userinfo/query/fragment."""
    parsed = urlsplit(uri)
    host = (parsed.hostname or "").lower()
    allowed_http = parsed.scheme == "http" and host in _LOCAL_HTTP_HOSTS
    if parsed.scheme == "https" or allowed_http:
        if parsed.username or parsed.password or parsed.fragment or parsed.query or not parsed.path.startswith("/"):
            msg = f"{label} OAuth redirect URI must be an absolute URL without userinfo, query, or fragment"
            raise ValueError(msg)
        return
    msg = f"{label} OAuth redirect URI must be https, or http on localhost"
    raise ValueError(msg)


def assert_cognito_redirect_uri(settings: Settings, redirect_uri: str) -> None:
    """Fail closed on Cognito Hosted UI redirect_uri (shape + optional allowlist)."""
    cleaned = redirect_uri.strip()
    try:
        require_exact_redirect_uri("Cognito", cleaned)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    path = urlsplit(cleaned).path
    if path != _COGNITO_CALLBACK_PATH:
        msg = f"Cognito redirect URI path must be {_COGNITO_CALLBACK_PATH}"
        raise ValueError(msg)
    allow = parse_redirect_allowlist(settings.cognito_oauth_redirect_uris)
    if allow and cleaned not in allow:
        msg = "Cognito redirect URI is not on the allowlist"
        raise ValueError(msg)


def _require_complete_oauth(label: str, client_id: str, client_secret: str, redirect_uris: str) -> None:
    parts = (client_id.strip(), client_secret.strip(), redirect_uris.strip())
    if not any(parts):
        return
    if not all(parts):
        msg = f"{label} OAuth requires client id, client secret, and redirect URI allowlist together"
        raise ValueError(msg)
    uris = parse_redirect_allowlist(redirect_uris)
    if not uris:
        msg = f"{label} OAuth redirect allowlist is empty"
        raise ValueError(msg)
    for uri in uris:
        require_exact_redirect_uri(label, uri)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton.

    jwt_secret_key is required and loaded from the environment by pydantic-settings;
    mypy cannot see that, so construction is explicit via model_validate of env.
    """
    return Settings()  # type: ignore[call-arg]


def clear_settings_cache() -> None:
    """Drop the cached Settings so the next :func:`get_settings` reloads env (rotation)."""
    get_settings.cache_clear()
    # Local import avoids a settings↔s3 cycle at module import time.
    from piggies_vetpharma_track.infrastructure.persistence.repositories.s3_document_store import (
        clear_s3_client_cache,
    )

    clear_s3_client_cache()
