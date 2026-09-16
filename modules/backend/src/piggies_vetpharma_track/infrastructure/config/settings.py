"""Runtime settings loaded from the environment (fail closed)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration. Secrets come from the environment only.

    Rotate ``JWT_SECRET_KEY`` by updating the managed runtime secret and
    restarting (or calling :func:`clear_settings_cache`) — no code change.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+psycopg://piggies:piggies@localhost:5432/piggies",
        description="Local-dev default only; production must inject DATABASE_URL.",
    )
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(default=60, ge=1)
    jwt_issuer: str = "piggies-vetpharma-track"

    # Scheduled scan intervals (seconds). Headroom target: duration ≤ 50% of interval.
    lot_expiry_scan_interval_seconds: int = Field(default=3600, ge=60)
    vfd_expiry_scan_interval_seconds: int = Field(default=3600, ge=60)
    reorder_policy_eval_interval_seconds: int = Field(default=86400, ge=60)

    @field_validator("jwt_secret_key")
    @classmethod
    def require_strong_secret(cls, value: str) -> str:
        """Reject short or placeholder secrets so misconfiguration fails closed."""
        cleaned = value.strip()
        if len(cleaned) < 32:
            msg = "JWT_SECRET_KEY must be at least 32 characters"
            raise ValueError(msg)
        return cleaned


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
