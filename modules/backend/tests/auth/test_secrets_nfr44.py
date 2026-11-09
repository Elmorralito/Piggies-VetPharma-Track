"""NFR-4.4 — secret configuration fail-closed and log redaction."""

from __future__ import annotations

import logging
import os
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from piggies_vetpharma_track.infrastructure.config.settings import (
    Settings,
    clear_settings_cache,
    get_settings,
)
from piggies_vetpharma_track.infrastructure.observability.logging_filter import (
    SecretRedactingFilter,
    redact_secrets,
)


def test_settings_reject_missing_jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    clear_settings_cache()
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("JWT_SECRET_KEY", None)
        with pytest.raises((ValidationError, TypeError, ValueError)):
            Settings()  # type: ignore[call-arg]


def test_settings_reject_short_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"jwt_secret_key": "too-short"})


def test_clear_settings_cache_reloads_rotated_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "rotated-secret-key-value-32chars!!")
    clear_settings_cache()
    first = get_settings()
    assert first.jwt_secret_key.startswith("rotated-secret")

    monkeypatch.setenv("JWT_SECRET_KEY", "second-rotated-secret-key-32chars!")
    clear_settings_cache()
    second = get_settings()
    assert second.jwt_secret_key.startswith("second-rotated")
    clear_settings_cache()


def test_redact_secrets_masks_jwt_password_and_db_url() -> None:
    assert "***" in redact_secrets("JWT_SECRET_KEY=super-secret-value-here")
    assert "***" in redact_secrets("password=hunter2")
    assert "***" in redact_secrets("Authorization: Bearer abc.def.ghi")
    redacted_pat = redact_secrets("token=vpt_abcdefghijklmnopqrstuvwxyz012345")
    assert "abcdefghijklmnopqrstuvwxyz012345" not in redacted_pat
    assert "vpt_***" in redacted_pat
    assert "***" in redact_secrets("client_secret=super-secret-value")
    assert "***" in redact_secrets("code_verifier=pkce-verifier-value")
    assert "***" in redact_secrets("id_token=header.payload.sig")
    assert "***" in redact_secrets("code=auth-code-should-not-appear")
    assert "INVALID_CREDENTIALS" in redact_secrets("error_code=INVALID_CREDENTIALS")
    redacted_url = redact_secrets("postgresql+psycopg://user:s3cret@localhost:5432/db")
    assert "s3cret" not in redacted_url
    assert "***" in redacted_url


def test_secret_redacting_filter_mutates_log_record() -> None:
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="jwt_secret_key=should-not-leak-this-value",
        args=(),
        exc_info=None,
    )
    assert SecretRedactingFilter().filter(record) is True
    assert "should-not-leak" not in str(record.msg)
    assert "***" in str(record.msg)
