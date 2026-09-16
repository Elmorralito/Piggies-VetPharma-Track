"""NFR-5.4 — OpenAPI contract snapshot and /api/v1 base-path guard."""

from __future__ import annotations

import json
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import API_V1_PREFIX, create_app

SNAPSHOT_PATH = Path(__file__).with_name("openapi.v1.json")


def _build_openapi() -> dict[str, object]:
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
    return app.openapi()


def test_api_routes_are_under_api_v1_prefix() -> None:
    schema = _build_openapi()
    paths = schema.get("paths", {})
    assert isinstance(paths, dict)
    assert paths, "OpenAPI paths must not be empty"
    for path in paths:
        assert isinstance(path, str)
        if path.startswith("/health"):
            continue
        assert path.startswith(API_V1_PREFIX), f"{path} is not under {API_V1_PREFIX}"


def test_openapi_snapshot_matches_committed_contract() -> None:
    """Fail CI on unapproved breaking/request-response schema changes.

    Compare parsed JSON (not raw text) so Prettier / indent differences do not
    fail the gate. To intentionally update the contract after review::

        UPDATE_OPENAPI_SNAPSHOT=1 poetry run pytest \\
          modules/backend/tests/contracts/test_openapi_contract.py
    """
    schema = _build_openapi()
    if os.environ.get("UPDATE_OPENAPI_SNAPSHOT") == "1":
        SNAPSHOT_PATH.write_text(
            json.dumps(schema, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    assert SNAPSHOT_PATH.is_file(), f"Missing OpenAPI snapshot at {SNAPSHOT_PATH}"
    expected = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    assert schema == expected, (
        "OpenAPI schema drifted from the committed snapshot. "
        "Review the semantic diff; if the change is intentional, re-run with "
        "UPDATE_OPENAPI_SNAPSHOT=1 and commit the updated openapi.v1.json."
    )
