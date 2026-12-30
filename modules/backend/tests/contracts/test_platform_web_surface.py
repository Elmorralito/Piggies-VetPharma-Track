"""Platform web layer (papita.web) behaviour the API now inherits (Step 5 of the papita adoption).

Covers: security headers scoped to ``/api``, the request body limit, metrics kept off the public
port, root-served OpenAPI/docs, and the readiness failure path.
"""

from __future__ import annotations

from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app

_MIN_BODY_LIMIT = 1024


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
        "jwt_issuer": "piggies-vetpharma-track-test",
        "jwt_expire_minutes": 30,
    }
    values.update(overrides)
    return Settings.model_validate(values)


def _build_app(**overrides: object) -> FastAPI:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return create_app(settings=_settings(**overrides), engine=engine, session_factory=factory)


def test_api_responses_carry_security_headers_and_no_store() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    response = client.get("/api/v1/__missing__")
    assert response.status_code == 404
    assert response.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_non_api_responses_skip_api_only_headers() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    response = client.get("/health/live")
    assert response.status_code == 200
    assert "content-security-policy" not in response.headers
    assert "cache-control" not in response.headers
    assert response.headers["x-content-type-options"] == "nosniff"


def test_body_over_limit_is_rejected_with_error_envelope() -> None:
    client = TestClient(_build_app(max_body_bytes=_MIN_BODY_LIMIT), raise_server_exceptions=False)
    response = client.post(
        "/api/v1/__missing__",
        content=b"x" * (_MIN_BODY_LIMIT + 1),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 413
    error = response.json()["error"]
    assert error["error_code"] == "PAYLOAD_TOO_LARGE"
    assert error["message"] == "The request body is too large."
    assert error["correlation_id"]


def test_metrics_endpoint_is_not_served() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    assert client.get("/metrics").status_code == 404


def test_root_openapi_and_docs_are_served_and_api_docs_are_not() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert schema.json()["info"]["title"] == "Piggies VetPharma Track"
    assert client.get("/docs").status_code == 200
    assert client.get("/docs/oauth2-redirect").status_code == 200
    assert client.get("/redoc").status_code == 200
    assert client.get("/api/docs").status_code == 404
    assert client.get("/api/openapi.json").status_code == 404


_HARDENED_HOSTS = ["piggies-vetpharma-backend", "127.0.0.1"]
# Hardened environments require REDIS_URL for shared rate limits; the client connects lazily.
_HARDENED_REDIS_URL = "redis://127.0.0.1:6379/0"


def test_hardened_environment_refuses_to_boot_without_explicit_hosts() -> None:
    with pytest.raises(ValidationError, match="allowed_hosts must be explicit"):
        _settings(environment="preprod")
    with pytest.raises(ValidationError, match="allowed_hosts must be explicit"):
        _settings(environment="prod", allowed_hosts=["*"])


def test_settings_mask_secrets_and_restrict_jwt_algorithm() -> None:
    with pytest.raises(ValidationError):
        _settings(jwt_algorithm="none")
    with pytest.raises(ValidationError):
        _settings(jwt_algorithm="RS256")
    configured = _settings(
        jwt_algorithm="HS384",
        document_s3_secret_access_key="s3-super-secret-value",
        kev_api_key="kev-super-secret-value",
    )
    rendered = repr(configured)
    assert "s3-super-secret-value" not in rendered
    assert "kev-super-secret-value" not in rendered
    assert configured.document_s3_secret_access_key.get_secret_value() == "s3-super-secret-value"
    assert configured.kev_api_key.get_secret_value() == "kev-super-secret-value"


def test_allowed_hosts_env_accepts_json_and_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-minimum-32-characters")
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("ALLOWED_HOSTS", '["piggies-vetpharma-backend","127.0.0.1"]')
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    assert Settings(_env_file=None).allowed_hosts == ["piggies-vetpharma-backend", "127.0.0.1"]

    monkeypatch.setenv("ALLOWED_HOSTS", " piggies-vetpharma-backend , 127.0.0.1 ")
    assert Settings(_env_file=None).allowed_hosts == ["piggies-vetpharma-backend", "127.0.0.1"]


@pytest.mark.parametrize("environment", ["preprod", "prod"])
def test_hardened_api_accepts_listed_service_host_on_schema(environment: str) -> None:
    client = TestClient(
        _build_app(environment=environment, allowed_hosts=_HARDENED_HOSTS, redis_url=_HARDENED_REDIS_URL),
        raise_server_exceptions=False,
    )
    response = client.get("/openapi.json", headers={"host": "piggies-vetpharma-backend:8000"})
    assert response.status_code == 200
    assert response.headers["strict-transport-security"].startswith("max-age=")
    assert client.get("/docs", headers={"host": "piggies-vetpharma-backend:8000"}).status_code == 404
    assert client.get("/docs/oauth2-redirect", headers={"host": "piggies-vetpharma-backend:8000"}).status_code == 404
    assert client.get("/redoc", headers={"host": "piggies-vetpharma-backend:8000"}).status_code == 404


def test_hardened_api_rejects_unlisted_host() -> None:
    client = TestClient(
        _build_app(environment="preprod", allowed_hosts=_HARDENED_HOSTS, redis_url=_HARDENED_REDIS_URL),
        raise_server_exceptions=False,
    )
    assert client.get("/openapi.json", headers={"host": "evil.example.com"}).status_code == 400


def test_probes_bypass_host_check_in_hardened_environment() -> None:
    client = TestClient(
        _build_app(environment="preprod", allowed_hosts=_HARDENED_HOSTS, redis_url=_HARDENED_REDIS_URL),
        raise_server_exceptions=False,
    )
    # Kubelet probes send the pod IP as Host; the platform lets /health through.
    assert client.get("/health/live", headers={"host": "192.0.2.7:8000"}).status_code == 200
    # Readiness also pings Redis (configured here, not running in unit tests); only assert the
    # host check does not reject the probe.
    assert client.get("/health/ready", headers={"host": "192.0.2.7:8000"}).status_code != 400


def test_local_environment_does_not_check_host() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    assert client.get("/openapi.json", headers={"host": "anything.example.com"}).status_code == 200
    assert "strict-transport-security" not in client.get("/openapi.json").headers


def test_readiness_fails_with_503_and_no_error_details() -> None:
    leak_marker = "-".join(["internal", "host", "detail", "marker"])

    def _broken_factory() -> Session:
        raise RuntimeError(leak_marker)

    engine = create_engine("sqlite+pysqlite:///:memory:")
    app = create_app(
        settings=_settings(),
        engine=engine,
        session_factory=cast(sessionmaker[Session], _broken_factory),
    )
    response = TestClient(app, raise_server_exceptions=False).get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "fail", "checks": {"postgres": "fail"}}
    assert leak_marker not in response.text
