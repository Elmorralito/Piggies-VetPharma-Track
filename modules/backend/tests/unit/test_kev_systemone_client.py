"""Unit tests for Kev-0.8B System One HTTP client, circuit breaker, and null adapter."""

from __future__ import annotations

import io
import json
from decimal import Decimal
from typing import Any
from urllib.error import HTTPError, URLError

from piggies_vetpharma_track.application.ai_call_budget import bind_ai_deadline, reset_ai_deadline
from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    ChoiceQuestion,
    NoulAnswer,
    NoulQuestion,
    ScoreAnswer,
    ScoreQuestion,
)
from piggies_vetpharma_track.infrastructure.ai.kev_systemone_client import (
    HttpKevDecisionClient,
    NullDecisionClient,
    build_decision_model_port,
)


class _FakeHttpResponse(io.BytesIO):
    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_http_kev_client_posts_systemone_and_parses_answers(monkeypatch: Any) -> None:
    captured: dict[str, Any] = {}

    def fake_urlopen(req: Any, timeout: float = 0) -> _FakeHttpResponse:
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["timeout"] = timeout
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeHttpResponse(
            json.dumps(
                {
                    "model": "kev-0.8b",
                    "answers": {
                        "bottleneck": {
                            "choice": "stock_out",
                            "confidence": 0.91,
                            "probabilities": {"stock_out": 0.91, "none": 0.09},
                        },
                        "escalate": {"noul": 0.77},
                        "health": {"score": 0.34},
                    },
                }
            ).encode("utf-8")
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = HttpKevDecisionClient(base_url="http://192.0.2.105:8009", api_key="secret-kev", timeout_seconds=6.5)
    resp = client.evaluate(
        state="Window summary",
        questions={
            "bottleneck": ChoiceQuestion(instructions="Pick", criteria={"stock_out": "OOS", "none": "OK"}),
            "escalate": NoulQuestion(instructions="Escalate?"),
            "health": ScoreQuestion(instructions="Score"),
        },
    )
    assert captured["url"] == "http://192.0.2.105:8009/v1/systemone"
    assert captured["auth"] == "Bearer secret-kev"
    assert captured["timeout"] == 6.5
    assert captured["body"]["model"] == "kev-latest"
    assert captured["body"]["questions"]["health"] == {
        "type": "score",
        "instructions": "Score",
        "criteria": ["0", "1"],
    }
    assert resp is not None
    assert isinstance(resp.answers["bottleneck"], ChoiceAnswer)
    assert resp.answers["bottleneck"].choice == "stock_out"
    assert isinstance(resp.answers["escalate"], NoulAnswer)
    assert resp.answers["escalate"].noul == Decimal("0.77")
    assert isinstance(resp.answers["health"], ScoreAnswer)
    assert resp.answers["health"].score == Decimal("0.34")


def test_http_kev_client_circuit_breaker_trips_on_url_error(monkeypatch: Any) -> None:
    calls = 0

    def failing_urlopen(req: Any, timeout: float = 0) -> None:
        nonlocal calls
        del req, timeout
        calls += 1
        raise URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", failing_urlopen)
    client = HttpKevDecisionClient(base_url="http://127.0.0.1:8009", circuit_cooldown_seconds=60.0)
    questions = {"escalate": NoulQuestion(instructions="Escalate?")}

    assert client.evaluate(state="s", questions=questions) is None
    # Second call short-circuits without hitting urlopen again.
    assert client.evaluate(state="s", questions=questions) is None
    assert calls == 1


def test_build_decision_model_port_binds_null_when_unconfigured() -> None:
    port = build_decision_model_port(base_url="", api_key="", timeout_seconds=8.0)
    assert isinstance(port, NullDecisionClient)
    assert port.evaluate(state="s", questions={"q": NoulQuestion(instructions="x")}) is None
    # Non-http(s) scheme must fail safe to NullDecisionClient instead of opening file:// URIs.
    bad_scheme = build_decision_model_port(base_url="file:///etc/passwd", api_key="", timeout_seconds=8.0)
    assert isinstance(bad_scheme, NullDecisionClient)


def test_http_kev_client_rejects_non_finite_numbers(monkeypatch: Any) -> None:
    def nan_urlopen(req: Any, timeout: float = 0) -> _FakeHttpResponse:
        del req, timeout
        return _FakeHttpResponse(json.dumps({"answers": {"escalate": {"noul": "NaN"}}}).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", nan_urlopen)
    client = HttpKevDecisionClient(base_url="http://192.0.2.105:8009")
    assert client.evaluate(state="s", questions={"escalate": NoulQuestion(instructions="?")}) is None
    assert client.last_failure_reason == "kev_bad_payload"


def test_http_kev_client_tolerates_single_timeout_before_opening_circuit(monkeypatch: Any) -> None:
    calls = 0

    def flaky_urlopen(req: Any, timeout: float = 0) -> _FakeHttpResponse:
        nonlocal calls
        del req, timeout
        calls += 1
        if calls <= 2:
            raise TimeoutError("read timed out")
        return _FakeHttpResponse(json.dumps({"answers": {"escalate": {"noul": 0.42}}}).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", flaky_urlopen)
    client = HttpKevDecisionClient(
        base_url="http://127.0.0.1:8009",
        circuit_cooldown_seconds=20.0,
        timeout_failure_threshold=3,
    )
    questions = {"escalate": NoulQuestion(instructions="Escalate?")}

    # First two timeouts must NOT trip the circuit.
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_timeout"
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_timeout"
    # Third call succeeds and clears the failure reason.
    resp = client.evaluate(state="s", questions=questions)
    assert resp is not None
    assert client.last_failure_reason is None
    assert calls == 3


def test_http_kev_client_opens_circuit_after_timeout_threshold_and_resets(monkeypatch: Any) -> None:
    calls = 0

    def timeout_urlopen(req: Any, timeout: float = 0) -> None:
        nonlocal calls
        del req, timeout
        calls += 1
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", timeout_urlopen)
    client = HttpKevDecisionClient(
        base_url="http://127.0.0.1:8009",
        circuit_cooldown_seconds=60.0,
        timeout_failure_threshold=2,
    )
    questions = {"escalate": NoulQuestion(instructions="Escalate?")}

    assert client.evaluate(state="s", questions=questions) is None
    assert client.evaluate(state="s", questions=questions) is None
    # Third call is short-circuited without hitting urlopen.
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_circuit_open"
    assert calls == 2

    # Explicit reset (operator retry) probes immediately and gets a fresh threshold window.
    client.reset_circuit()
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_timeout"
    assert calls == 3


def test_http_kev_client_http_4xx_does_not_trip_circuit_while_5xx_does(monkeypatch: Any) -> None:
    calls = 0

    def http_error_urlopen(req: Any, timeout: float = 0) -> None:
        nonlocal calls
        del req, timeout
        calls += 1
        code = 401 if calls <= 2 else 502
        raise HTTPError("http://127.0.0.1:8009/v1/systemone", code, "err", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr("urllib.request.urlopen", http_error_urlopen)
    client = HttpKevDecisionClient(base_url="http://127.0.0.1:8009", circuit_cooldown_seconds=60.0)
    questions = {"escalate": NoulQuestion(instructions="Escalate?")}

    # 401 records kev_http_401 without tripping the circuit.
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_http_401"
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_http_401"
    # 502 trips the circuit immediately.
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_http_502"
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_circuit_open"
    assert calls == 3


def test_http_kev_client_diagnostics_and_health_check(monkeypatch: Any) -> None:
    import concurrent.futures

    seen_urls: list[str] = []

    def ok_urlopen(req: Any, timeout: float = 0) -> _FakeHttpResponse:
        del timeout
        seen_urls.append(req.full_url)
        if req.full_url.endswith("/v1/models"):
            return _FakeHttpResponse(b'{"models":[]}')
        return _FakeHttpResponse(json.dumps({"answers": {"escalate": {"noul": 0.5}}}).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", ok_urlopen)
    client = HttpKevDecisionClient(base_url="http://172.16.20.14:8009")

    assert client.health_check() is True
    assert seen_urls[-1] == "http://172.16.20.14:8009/v1/models"

    # Run evaluate on a worker thread and assert main thread reads diagnostics.
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(client.evaluate, state="s", questions={"escalate": NoulQuestion(instructions="?")}).result()
    diag = client.last_diagnostics()
    assert isinstance(diag["latency_ms"], float)
    assert diag["http_status"] == 200
    assert diag["circuit_state"] == "closed"
    assert diag["failure_reason"] is None


def test_http_kev_client_fresh_timeout_window_after_cooldown(monkeypatch: Any) -> None:
    now = 100.0
    calls = 0

    def fake_monotonic() -> float:
        return now

    def timeout_urlopen(req: Any, timeout: float = 0) -> None:
        nonlocal calls
        del req, timeout
        calls += 1
        raise TimeoutError("timed out")

    monkeypatch.setattr("piggies_vetpharma_track.infrastructure.ai.kev_systemone_client.time.monotonic", fake_monotonic)
    monkeypatch.setattr("urllib.request.urlopen", timeout_urlopen)
    client = HttpKevDecisionClient(
        base_url="http://127.0.0.1:8009",
        circuit_cooldown_seconds=20.0,
        timeout_failure_threshold=2,
    )
    questions = {"escalate": NoulQuestion(instructions="Escalate?")}

    # Two timeouts open the circuit and reset the consecutive timeout counter.
    assert client.evaluate(state="s", questions=questions) is None
    assert client.evaluate(state="s", questions=questions) is None
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_circuit_open"

    # After cooldown expires, a single timeout must NOT immediately re-open the circuit.
    now += 25.0
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_timeout"
    assert client.evaluate(state="s", questions=questions) is None
    assert client.last_failure_reason == "kev_timeout"
    assert calls == 4


def test_http_kev_client_clamps_timeout_and_skips_call_when_budget_exhausted(monkeypatch: Any) -> None:
    import time

    seen: list[float] = []

    def fake_urlopen(req: Any, timeout: float = 0) -> _FakeHttpResponse:
        del req
        seen.append(timeout)
        return _FakeHttpResponse(
            json.dumps({"model": "kev-0.8b", "answers": {"escalate": {"noul": 0.4}}}).encode("utf-8")
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = HttpKevDecisionClient(base_url="http://127.0.0.1:8009", timeout_seconds=8.0)
    questions = {"escalate": NoulQuestion(instructions="Escalate?")}

    token = bind_ai_deadline(time.monotonic() + 1.1)
    try:
        assert client.evaluate(state="s", questions=questions) is not None
    finally:
        reset_ai_deadline(token)
    assert seen and 0.1 <= seen[0] <= 1.1

    token = bind_ai_deadline(time.monotonic() - 0.01)
    try:
        assert client.evaluate(state="s", questions=questions) is None
        assert client.last_failure_reason == "kev_budget_exhausted"
    finally:
        reset_ai_deadline(token)
    assert len(seen) == 1
