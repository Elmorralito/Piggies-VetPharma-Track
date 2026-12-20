"""Unit tests for PVT-004 ``papita.jobs`` Hatchet and worker facades (v0.2.0 / hatchet-sdk v2)."""

from __future__ import annotations

import base64
import json
import secrets
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from papita.jobs import HatchetAdapter, run_outbox_relay
from pydantic import ValidationError

from piggies_vetpharma_track.infrastructure.orchestrator.adapter import (
    CronTaskInput,
    build_hatchet_adapter,
    build_hatchet_settings,
    singleton_cron_concurrency,
)
from piggies_vetpharma_track.infrastructure.orchestrator.insights_jobs import (
    HatchetInsightsJobDispatcher,
    InsightsJobInput,
    build_insights_job_task,
)
from piggies_vetpharma_track.infrastructure.orchestrator.outbox_projector import (
    build_outbox_projector_tasks,
)
from piggies_vetpharma_track.infrastructure.orchestrator.receipt_extract import (
    ReceiptExtractInput,
    build_receipt_extract_reconcile_task,
    build_receipt_extract_task,
)
from piggies_vetpharma_track.infrastructure.orchestrator.scans import build_scan_tasks
from piggies_vetpharma_track.infrastructure.workers.cli import _run_loop


def _b64(data: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


def _fake_jwt(**claims: str) -> str:
    """Build a JWT-shaped test token at runtime (never signed, never sent)."""
    body = {
        "sub": "tenant-test",
        "server_url": "https://hatchet.example.com",
        "grpc_broadcast_address": "hatchet.example.com:443",
        **claims,
    }
    return f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(body)}.{secrets.token_urlsafe(32)}"


class _FakeNonRetryableError(Exception):
    pass


class _FakeHatchetClient:
    def __init__(self, config: Any = None) -> None:
        self.config = config
        self.registered: list[tuple[dict[str, Any], Any]] = []

    def task(self, **options: Any) -> Any:
        def _decorator(fn: Any) -> Any:
            self.registered.append((options, fn))
            return SimpleNamespace(fn=fn, options=options)

        return _decorator

    def worker(
        self,
        name: str,
        *,
        slots: int | None = None,
        workflows: list[Any] | None = None,
        labels: list[Any] | None = None,
    ) -> Any:
        return SimpleNamespace(name=name, slots=slots, workflows=workflows, labels=labels)


def _fake_adapter() -> tuple[HatchetAdapter, _FakeHatchetClient]:
    sdk = SimpleNamespace(
        Hatchet=_FakeHatchetClient,
        ClientConfig=SimpleNamespace,
        ConcurrencyStrategy=SimpleNamespace,
        WorkerLabel=SimpleNamespace,
        NonRetryableError=_FakeNonRetryableError,
    )
    client = _FakeHatchetClient()
    return build_hatchet_adapter(client=client, sdk=sdk), client


def test_build_hatchet_settings_prefers_papita_env_over_legacy() -> None:
    papita_token = _fake_jwt()
    legacy_token = _fake_jwt()
    settings = build_hatchet_settings(
        environ={
            "PAPITA_HATCHET_TOKEN": papita_token,
            "HATCHET_CLIENT_TOKEN": legacy_token,
            "PAPITA_HATCHET_HOST_PORT": "hatchet.example.com:443",
            "PAPITA_HATCHET_SERVER_URL": "https://hatchet.example.com",
            "PAPITA_HATCHET_NAMESPACE": "piggies",
        },
        worker_slots=2,
    )
    assert settings.token.get_secret_value() == papita_token
    assert settings.namespace == "piggies"
    assert settings.worker_slots == 2


def test_build_hatchet_settings_legacy_cluster_local_plaintext_fallback() -> None:
    token = _fake_jwt(
        server_url="http://hatchet-lite.orchestrator.svc.cluster.local:8080",
        grpc_broadcast_address="hatchet-lite-grpc.orchestrator.svc.cluster.local:7070",
    )
    settings = build_hatchet_settings(
        environ={
            "HATCHET_CLIENT_TOKEN": token,
            "HATCHET_CLIENT_HOST_PORT": "hatchet-lite-grpc.orchestrator.svc.cluster.local:7070",
            "HATCHET_CLIENT_TLS_STRATEGY": "none",
        }
    )
    assert settings.tls_strategy == "none"
    assert settings.allow_cluster_plaintext is True


def test_build_hatchet_settings_rejects_plaintext_on_non_cluster_host() -> None:
    token = _fake_jwt()
    with pytest.raises(ValidationError):
        build_hatchet_settings(
            environ={
                "HATCHET_CLIENT_TOKEN": token,
                "HATCHET_CLIENT_HOST_PORT": "hatchet.example.com:7070",
                "HATCHET_CLIENT_TLS_STRATEGY": "none",
            }
        )


def test_build_hatchet_settings_rejects_userinfo_query_and_bad_namespace() -> None:
    token_bad_url = _fake_jwt(
        server_url="http://user:pass@hatchet-lite.orchestrator.svc.cluster.local:8080",
        grpc_broadcast_address="hatchet-lite-grpc.orchestrator.svc.cluster.local:7070",
    )
    with pytest.raises(ValidationError):
        build_hatchet_settings(
            environ={
                "HATCHET_CLIENT_TOKEN": token_bad_url,
                "HATCHET_CLIENT_HOST_PORT": "hatchet-lite-grpc.orchestrator.svc.cluster.local:7070",
                "HATCHET_CLIENT_TLS_STRATEGY": "none",
            }
        )

    token_ok = _fake_jwt(
        server_url="http://hatchet-lite.orchestrator.svc.cluster.local:8080",
        grpc_broadcast_address="hatchet-lite-grpc.orchestrator.svc.cluster.local:7070",
    )
    with pytest.raises(ValidationError):
        build_hatchet_settings(
            environ={
                "HATCHET_CLIENT_TOKEN": token_ok,
                "HATCHET_CLIENT_HOST_PORT": "hatchet-lite-grpc.orchestrator.svc.cluster.local:7070",
                "HATCHET_CLIENT_TLS_STRATEGY": "none",
                "PAPITA_HATCHET_NAMESPACE": "BAD NAMESPACE",
            }
        )


def test_receipt_extract_task_registers_with_tenant_concurrency_and_non_retryable() -> None:
    adapter, _client = _fake_adapter()
    task = build_receipt_extract_task(adapter)
    assert task.options["name"] == "receipt-extract"
    assert task.options["backoff_max"] == timedelta(seconds=120)
    assert task.options["concurrency"].expression == '"tenant:" + input.tenant_id'
    assert task.options["concurrency"].strategy == "GROUP_ROUND_ROBIN"

    with pytest.raises(_FakeNonRetryableError) as exc_info:
        task.fn({"tenant_id": "secret-bad-value", "receipt_import_id": str(uuid4())}, None)
    assert "secret-bad-value" not in str(exc_info.value)


def test_insights_job_task_registers_with_tenant_concurrency_and_non_retryable() -> None:
    adapter, _client = _fake_adapter()
    task = build_insights_job_task(adapter)
    assert task.options["name"] == "insights-async-job"
    assert task.options["backoff_max"] == timedelta(seconds=60)
    assert task.options["concurrency"].expression == '"tenant:" + input.tenant_id'

    with pytest.raises(_FakeNonRetryableError) as exc_info:
        task.fn({"tenant_id": str(uuid4()), "job_id": "leaked-job-value"}, None)
    assert "leaked-job-value" not in str(exc_info.value)


def test_cron_tasks_and_worker_register_through_adapter() -> None:
    from piggies_vetpharma_track.infrastructure.config.settings import Settings

    cfg = Settings(jwt_secret_key="test-" + "x" * 32)  # type: ignore[arg-type]
    adapter, _client = _fake_adapter()
    scans = build_scan_tasks(adapter, settings=cfg)
    outbox_proj = build_outbox_projector_tasks(adapter, settings=cfg)
    reconcile = build_receipt_extract_reconcile_task(adapter, settings=cfg)

    assert [t.options["name"] for t in scans] == [
        "lot-expiry-scan",
        "vfd-expiry-scan",
        "reorder-policy-eval",
    ]
    assert [t.options["name"] for t in outbox_proj] == ["outbox-relay", "stock-projector"]
    assert reconcile.options["name"] == "receipt-extract-reconcile"
    assert reconcile.options["concurrency"] == singleton_cron_concurrency(adapter)
    assert CronTaskInput.model_validate({"ignored": 1}) == CronTaskInput()

    worker = adapter.worker(
        "piggies-worker-realtime",
        [*scans, *outbox_proj],
        slots=2,
        labels={"workload": "realtime", "app": "piggies-vetpharma-track"},
    )
    assert worker.name == "piggies-worker-realtime"
    assert worker.slots == 2
    assert {(lbl.key, lbl.value) for lbl in worker.labels} == {
        ("workload", "realtime"),
        ("app", "piggies-vetpharma-track"),
    }


def test_cli_run_loop_once_uses_polling_worker_and_reports_exit_code() -> None:
    called: list[int] = []
    assert _run_loop(name="ok", once=True, interval_seconds=1.0, tick=lambda: called.append(1)) == 0
    assert called == [1]

    def _boom() -> None:
        raise RuntimeError("transient")

    assert _run_loop(name="fail", once=True, interval_seconds=1.0, tick=_boom) == 1


def test_run_outbox_relay_drains_relay_like_batches() -> None:
    batches = [100, 3]

    class _FakeRelay:
        batch_size = 100

        def relay_once(self) -> int:
            return batches.pop(0) if batches else 0

    total = run_outbox_relay(_FakeRelay(), interval=0.1, jitter=0.0, max_iterations=1, sleep=lambda _: None)
    assert total == 103
    assert ReceiptExtractInput(tenant_id=str(uuid4()), receipt_import_id=str(uuid4()))
    assert InsightsJobInput(tenant_id=str(uuid4()), job_id=str(uuid4()))


def test_multi_tenant_outbox_relay_returns_published_not_failed_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from piggies_vetpharma_track.infrastructure.workers import outbox_relay as mod

    calls = 0

    def _fake_all_tenants(**_kwargs: Any) -> list[mod.OutboxRelayOutcome]:
        nonlocal calls
        calls += 1
        return [mod.OutboxRelayOutcome(tenant_id=uuid4(), claimed=100, published=0, failed=100)]

    monkeypatch.setattr(mod, "run_outbox_relay_all_tenants", _fake_all_tenants)
    relay = mod.MultiTenantOutboxRelay(session_factory=SimpleNamespace(), batch_size=100)  # type: ignore[arg-type]
    total = run_outbox_relay(relay, interval=0.1, jitter=0.0, max_iterations=1, sleep=lambda _: None)
    assert total == 0
    assert calls == 1


def test_insights_job_dispatcher_enqueues_and_swallows_errors() -> None:
    seen: list[tuple[Any, dict[str, Any]]] = []

    class _Capture:
        def run(self, payload: Any, **kwargs: Any) -> None:
            seen.append((payload, kwargs))

    tenant_id, job_id = uuid4(), uuid4()
    HatchetInsightsJobDispatcher(task=_Capture()).enqueue_insights_job(tenant_id=tenant_id, job_id=job_id)
    assert seen == [(InsightsJobInput(tenant_id=str(tenant_id), job_id=str(job_id)), {"wait_for_result": False})]

    class _Boom:
        def run(self, *_args: Any, **_kwargs: Any) -> None:
            raise RuntimeError("hatchet down")

    HatchetInsightsJobDispatcher(task=_Boom()).enqueue_insights_job(tenant_id=tenant_id, job_id=job_id)
