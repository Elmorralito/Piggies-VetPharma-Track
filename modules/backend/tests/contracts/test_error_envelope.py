"""Every error body uses the standard envelope, including the framework and unexpected-error paths.

Domain errors are covered by ``test_error_shapes.py``. This module covers what that snapshot does not:
unknown routes, request validation, and unhandled exceptions. Each body must be
``{"error": {"error_code", "message", "details", "correlation_id"}}`` and its ``correlation_id``
must match the ``X-Correlation-ID`` header of the same response.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.observability.request_context import CORRELATION_HEADER
from piggies_vetpharma_track.presentation.api.app import create_app

ENVELOPE_KEYS = {"error_code", "message", "details", "correlation_id"}
SECRET_MARKER = "internal-detail-do-not-leak"


def _build_app() -> FastAPI:
    settings = Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "jwt_expire_minutes": 30,
        },
    )
    engine = create_engine("sqlite+pysqlite:///:memory:")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app(settings=settings, engine=engine, session_factory=factory)

    @app.get("/__envelope__/typed/{count}")
    def _typed(count: int) -> dict[str, int]:
        return {"count": count}

    @app.get("/__envelope__/boom")
    def _boom() -> None:
        raise RuntimeError(SECRET_MARKER)

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(_build_app(), raise_server_exceptions=False)


def _assert_envelope(response: Any, *, status: int, error_code: str) -> dict[str, Any]:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == ENVELOPE_KEYS
    assert error["error_code"] == error_code
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], dict)
    assert error["correlation_id"] == response.headers[CORRELATION_HEADER]
    return error


def test_unknown_route_uses_envelope(client: TestClient) -> None:
    response = client.get("/__envelope__/missing")

    _assert_envelope(response, status=404, error_code="NOT_FOUND")


def test_request_validation_uses_envelope_and_does_not_echo_input(client: TestClient) -> None:
    response = client.get("/__envelope__/typed/not-a-number")

    error = _assert_envelope(response, status=422, error_code="VALIDATION_ERROR")
    assert error["details"]["errors"]
    assert "not-a-number" not in response.text


def test_unhandled_exception_uses_envelope_without_internals(client: TestClient) -> None:
    correlation = str(uuid.uuid4())

    response = client.get("/__envelope__/boom", headers={CORRELATION_HEADER: correlation})

    error = _assert_envelope(response, status=500, error_code="INTERNAL_ERROR")
    assert error["message"] == "An unexpected error occurred."
    assert error["correlation_id"] == correlation
    assert SECRET_MARKER not in response.text
