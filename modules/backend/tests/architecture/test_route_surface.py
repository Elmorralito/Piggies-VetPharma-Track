"""Feature-parity guard: no HTTP route may disappear while the app plumbing is replaced.

Unlike ``contracts/test_openapi_contract.py`` (exact schema equality, regenerated on
intentional changes), this inventory only fails on *removals*. New routes pass; refresh the
inventory after review with::

    UPDATE_ROUTE_SURFACE_SNAPSHOT=1 poetry run pytest \\
      modules/backend/tests/architecture/test_route_surface.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app

SNAPSHOT_PATH = Path(__file__).with_name("route_surface.v1.json")
HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete"})
# Served outside the OpenAPI schema; the workbench /docs page fetches /openapi.json.
NON_SCHEMA_ROUTES = ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc")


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
    return create_app(settings=settings, engine=engine, session_factory=factory)


def _schema_surface(app: FastAPI) -> set[str]:
    paths = app.openapi().get("paths", {})
    return {
        f"{method.upper()} {path}"
        for path, operations in paths.items()
        for method in operations
        if method in HTTP_METHODS
    }


def test_no_schema_route_is_removed() -> None:
    current = _schema_surface(_build_app())
    if os.environ.get("UPDATE_ROUTE_SURFACE_SNAPSHOT") == "1":
        SNAPSHOT_PATH.write_text(json.dumps(sorted(current), indent=2) + "\n", encoding="utf-8")
    assert SNAPSHOT_PATH.is_file(), f"Missing route inventory at {SNAPSHOT_PATH}"
    expected = set(json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8")))
    missing = sorted(expected - current)
    assert not missing, f"Routes removed from the API surface: {missing}"


def test_non_schema_routes_are_still_served() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    for path in NON_SCHEMA_ROUTES:
        status = client.get(path).status_code
        assert status not in {404, 405}, f"{path} is no longer served (HTTP {status})"
