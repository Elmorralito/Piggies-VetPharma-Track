"""Feature-parity guard: every domain error keeps its HTTP status and error body.

Each registered domain exception is raised from a probe route and the client-visible response
(status, ``error_code``, ``message``, ``details``, ``Retry-After``) is compared with the
committed snapshot. The check goes through HTTP so it holds whether errors are rendered by
per-exception handlers or by an error registry. ``correlation_id`` in the body is ignored
because adding it is allowed. Refresh after an intentional, reviewed change with::

    UPDATE_ERROR_SHAPES_SNAPSHOT=1 poetry run pytest \\
      modules/backend/tests/contracts/test_error_shapes.py
"""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app

SNAPSHOT_PATH = Path(__file__).with_name("error_shapes.v1.json")
PROBE_ROUTE = "/__parity_probe__/{name}"
PROBE_ERROR_CODE = "PROBE_ERROR_CODE"
PROBE_MESSAGE = "probe message"
PROBE_DETAILS = {"probe_detail": "probe-value"}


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


def _type_name(exc_type: type[BaseException]) -> str:
    return f"{exc_type.__module__}:{exc_type.__qualname__}"


def _import_type(name: str) -> type[BaseException]:
    module_name, _, qualname = name.partition(":")
    obj: Any = importlib.import_module(module_name)
    for part in qualname.split("."):
        obj = getattr(obj, part)
    return obj


def _registered_domain_errors(app: FastAPI) -> list[type[BaseException]]:
    framework_defaults = set(FastAPI().exception_handlers)
    return [key for key in app.exception_handlers if isinstance(key, type) and key not in framework_defaults]


def _probe(exc_type: type[BaseException]) -> BaseException:
    """Instance of ``exc_type`` with fixed attributes, bypassing its constructor."""

    def __init__(self: BaseException) -> None:
        BaseException.__init__(self, PROBE_MESSAGE)
        object.__setattr__(self, "error_code", PROBE_ERROR_CODE)
        object.__setattr__(self, "message", PROBE_MESSAGE)
        object.__setattr__(self, "details", dict(PROBE_DETAILS))

    def __getattr__(_self: BaseException, name: str) -> str:
        if name.startswith("__"):
            raise AttributeError(name)
        return f"<probe:{name}>"

    probe_type = type(f"Probe{exc_type.__name__}", (exc_type,), {"__init__": __init__, "__getattr__": __getattr__})
    return probe_type()


def _observe(client: TestClient, name: str) -> dict[str, Any]:
    response = client.get(PROBE_ROUTE.format(name=name))
    observed: dict[str, Any] = {"status": response.status_code}
    if "retry-after" in response.headers:
        observed["retry_after"] = response.headers["retry-after"]
    try:
        body = response.json()
    except ValueError:
        observed["body_text"] = response.text
        return observed
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        error = dict(body["error"])
        error.pop("correlation_id", None)
        observed["error"] = error
    else:
        observed["body"] = body
    return observed


def _client_for(app: FastAPI, exc_types: list[type[BaseException]]) -> TestClient:
    probes = {_type_name(exc_type): exc_type for exc_type in exc_types}

    def raise_probe(name: str) -> None:
        raise _probe(probes[name])

    app.add_api_route(PROBE_ROUTE, raise_probe, methods=["GET"], include_in_schema=False)
    return TestClient(app, raise_server_exceptions=False)


def test_domain_error_responses_match_snapshot() -> None:
    app = _build_app()
    if os.environ.get("UPDATE_ERROR_SHAPES_SNAPSHOT") == "1":
        exc_types = _registered_domain_errors(app)
        client = _client_for(app, exc_types)
        snapshot = {_type_name(t): _observe(client, _type_name(t)) for t in exc_types}
        SNAPSHOT_PATH.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    assert SNAPSHOT_PATH.is_file(), f"Missing error-shape snapshot at {SNAPSHOT_PATH}"
    expected: dict[str, Any] = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    assert expected, "error-shape snapshot must not be empty"

    client = _client_for(app, [_import_type(name) for name in expected])
    drifted = {
        name: {"expected": shape, "actual": actual}
        for name, shape in expected.items()
        if (actual := _observe(client, name)) != shape
    }
    assert not drifted, f"Domain error responses changed: {json.dumps(drifted, indent=2)}"
