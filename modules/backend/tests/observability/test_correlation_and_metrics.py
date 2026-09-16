"""NFR-7.1 / NFR-7.2 — correlation propagation and structured observability."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.domain.replenishment.errors import StaleVersionError
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.observability.metric_names import (
    METRIC_OUTBOX_DELIVERY_FAILED,
    METRIC_STALE_APPROVAL,
)
from piggies_vetpharma_track.infrastructure.observability.metrics import get_platform_metrics
from piggies_vetpharma_track.infrastructure.observability.request_context import (
    CORRELATION_HEADER,
    get_correlation_id,
    get_idempotency_key,
    reset_request_context,
    set_request_context,
)
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import OutboxEvent
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import (
    SqlAlchemyOutboxWriter,
)
from piggies_vetpharma_track.infrastructure.workers.outbox_relay import (
    outbox_event_as_dict,
    run_outbox_relay_for_tenant,
)
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings


@pytest.fixture
def auth_settings() -> Settings:
    return Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "jwt_expire_minutes": 30,
        },
    )


@pytest.fixture
def api_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_correlation_header_echoed_on_health(api_client: TestClient) -> None:
    correlation = str(uuid.uuid4())
    response = api_client.get("/health/live", headers={CORRELATION_HEADER: correlation})
    assert response.status_code == 200
    assert response.headers.get(CORRELATION_HEADER) == correlation


def test_outbox_inherits_context_correlation_and_idempotency(db_engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    correlation = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'Obs', :slug)"),
            {"id": tenant_id, "slug": f"obs-{tenant_id.hex[:8]}"},
        )
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    tokens = set_request_context(
        correlation_id=str(correlation),
        idempotency_key="obs-idem-1",
    )
    try:
        assert get_correlation_id() == str(correlation)
        assert get_idempotency_key() == "obs-idem-1"
        event_id = SqlAlchemyOutboxWriter(session).append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type="obs.probe",
                aggregate_type="probe",
                aggregate_id=uuid.uuid4(),
                payload={"n": 1},
            ),
        )
        session.commit()
        row = session.get(OutboxEvent, (tenant_id, event_id))
        assert row is not None
        assert row.correlation_id == correlation
        assert row.idempotency_key == "obs-idem-1"
        payload = outbox_event_as_dict(row)
        assert payload["correlation_id"] == str(correlation)
        assert payload["idempotency_key"] == "obs-idem-1"
    finally:
        reset_request_context(tokens)
        session.close()


def test_stale_approval_increments_metric_and_logs_structured(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metrics = get_platform_metrics()
    before = metrics.snapshot()["counters"].get(METRIC_STALE_APPROVAL, 0.0)
    logged: list[tuple[int, str]] = []

    def _capture_log(*, status_code: int, error_code: str, message: str) -> None:
        logged.append((status_code, error_code))
        # Still emit metrics for compliance statuses via original helper pieces.
        if status_code in {403, 422}:
            get_platform_metrics().increment(
                name="compliance_http_response",
                labels={"status_code": str(status_code), "error_code": error_code},
            )

    monkeypatch.setattr(
        "piggies_vetpharma_track.presentation.api.errors._log_api_error",
        _capture_log,
    )

    @api_client.app.get("/__test/stale")
    def _raise_stale() -> None:
        raise StaleVersionError(details={"current_version": 2, "expected_version": 1})

    response = api_client.get(
        "/__test/stale",
        headers={CORRELATION_HEADER: str(uuid.uuid4()), "Idempotency-Key": "stale-1"},
    )
    assert response.status_code == 409
    after = metrics.snapshot()["counters"].get(METRIC_STALE_APPROVAL, 0.0)
    assert after == before + 1
    assert (409, "STALE_VERSION") in logged


def test_outbox_delivery_failure_increments_metric(db_engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'Fail', :slug)"),
            {"id": tenant_id, "slug": f"fail-{tenant_id.hex[:8]}"},
        )
        conn.execute(
            text(
                """
                INSERT INTO outbox_event (
                    tenant_id, id, event_type, aggregate_type, aggregate_id,
                    payload, publish_status, attempt_count
                ) VALUES (
                    :t, :id, 'fail.probe', 'probe', :agg, '{}'::jsonb, 'pending', 0
                )
                """
            ),
            {"t": tenant_id, "id": uuid.uuid4(), "agg": uuid.uuid4()},
        )
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    metrics = get_platform_metrics()
    before = metrics.snapshot()["counters"].get(METRIC_OUTBOX_DELIVERY_FAILED, 0.0)
    try:
        outcome = run_outbox_relay_for_tenant(
            session=session,
            tenant_id=tenant_id,
            sink=lambda _event: False,
        )
        assert outcome.failed == 1
    finally:
        session.close()
    after = metrics.snapshot()["counters"].get(METRIC_OUTBOX_DELIVERY_FAILED, 0.0)
    assert after == before + 1
