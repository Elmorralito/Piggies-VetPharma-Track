"""Unit tests for FinSentQwen-14B llama.cpp client, 3x5120 head math, and non-fatal binding."""

from __future__ import annotations

import io
import json
import math
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.error import URLError

import pytest

from piggies_vetpharma_track.application.ai_call_budget import bind_ai_deadline, reset_ai_deadline
from piggies_vetpharma_track.application.ports.financial_aspect_model import ASPECTS
from piggies_vetpharma_track.infrastructure.ai.finsentqwen_llama_client import (
    HttpFinSentQwenLlamaClient,
    NullFinancialAspectClient,
    build_5_aspect_prefixes,
    build_financial_aspect_model_port,
    coerce_embedding_vector,
    project_score_head,
)


class _FakeHttpResponse(io.BytesIO):
    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def _write_score_head(tmp_path: Path) -> Path:
    weight = [
        [0.1 if idx == 0 else 0.0 for idx in range(5120)],
        [0.2 if idx == 1 else 0.0 for idx in range(5120)],
        [0.05 if idx == 2 else 0.0 for idx in range(5120)],
    ]
    bias = [0.1, -0.2, 0.0]
    target = tmp_path / "finsentqwen-score-head.json"
    target.write_text(json.dumps({"score_weight": weight, "score_bias": bias}), encoding="utf-8")
    return target


def test_coerce_embedding_vector_flat_and_pooling_none() -> None:
    flat = [0.0] * 5120
    flat[3] = 1.5
    assert coerce_embedding_vector(flat)[3] == 1.5
    nested = [[0.0] * 5120, flat]
    assert coerce_embedding_vector(nested)[3] == 1.5
    with pytest.raises(ValueError, match="non-empty"):
        coerce_embedding_vector([])


def test_progressive_prefixes_and_softmax_projection(tmp_path: Path, monkeypatch: Any) -> None:
    head_path = _write_score_head(tmp_path)
    prefixes = build_5_aspect_prefixes("AgroRB", "x" * 3000)
    assert len(prefixes) == 5
    for idx in range(1, 5):
        assert prefixes[idx].startswith(prefixes[idx - 1])
    assert len(prefixes[0]) < 2700

    # Reference math check
    vec = [0.0] * 5120
    vec[0] = 2.0
    vec[1] = 5.0
    vec[2] = 1.0
    w = json.loads(head_path.read_text(encoding="utf-8"))["score_weight"]
    b = json.loads(head_path.read_text(encoding="utf-8"))["score_bias"]
    p_pos, p_neg, p_none = project_score_head(vec, w, b)
    logits = [0.1 * 2.0 + 0.1, 0.2 * 5.0 - 0.2, 0.05 * 1.0 + 0.0]
    exps = [math.exp(v - max(logits)) for v in logits]
    exp_probs = [Decimal(f"{(e / sum(exps)):.4f}") for e in exps]
    assert (p_pos, p_neg, p_none) == tuple(exp_probs)

    calls: list[str] = []

    def fake_urlopen(req: Any, timeout: float = 0) -> _FakeHttpResponse:
        del timeout
        assert req.get_header("Authorization") == "Bearer fq-secret"
        payload = json.loads(req.data.decode("utf-8"))
        if req.full_url.endswith("/tokenize"):
            calls.append("tokenize")
            # Five tokens → last index 4
            return _FakeHttpResponse(json.dumps({"tokens": [1, 2, 3, 4, 5]}).encode("utf-8"))
        assert req.full_url.endswith("/embeddings")
        calls.append("embeddings")
        assert payload.get("embd_normalize") == -1
        assert payload.get("output_indices") == [4]
        assert isinstance(payload.get("content"), list) and len(payload["content"]) == 1
        # Last-token-only response (flat or single nested row).
        return _FakeHttpResponse(json.dumps([{"index": 0, "embedding": vec}]).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = HttpFinSentQwenLlamaClient(
        base_url="http://192.0.2.105:8080",
        score_head_path=head_path,
        api_key="fq-secret",
    )
    scores = client.score_passage(company="AgroRB", passage_text="Summary")
    assert scores is not None
    assert set(scores.keys()) == set(ASPECTS)
    assert scores["financial performance"].label == "negative"
    assert calls.count("tokenize") == 5
    assert calls.count("embeddings") == 5


def test_finsentqwen_rejects_bad_dimension_and_trips_circuit(tmp_path: Path, monkeypatch: Any) -> None:
    head_path = _write_score_head(tmp_path)
    with pytest.raises(ValueError, match="Expected embedding dim 5120"):
        project_score_head([0.0] * 128, [[0.0] * 5120] * 3, [0.0, 0.0, 0.0])

    calls = 0

    def failing_urlopen(req: Any, timeout: float = 0) -> None:
        nonlocal calls
        del req, timeout
        calls += 1
        raise URLError("timeout")

    monkeypatch.setattr("urllib.request.urlopen", failing_urlopen)
    client = HttpFinSentQwenLlamaClient(
        base_url="http://127.0.0.1:8080",
        score_head_path=head_path,
        circuit_cooldown_seconds=60.0,
    )
    assert client.score_passage(company="AgroRB", passage_text="s") is None
    assert client.score_passage(company="AgroRB", passage_text="s") is None
    assert calls == 1


def test_build_financial_port_is_non_fatal_when_missing_or_malformed(tmp_path: Path) -> None:
    assert isinstance(
        build_financial_aspect_model_port(
            base_url="",
            api_key="",
            score_head_path="",
            timeout_seconds=20.0,
        ),
        NullFinancialAspectClient,
    )
    assert isinstance(
        build_financial_aspect_model_port(
            base_url="http://192.0.2.105:8080",
            api_key="",
            score_head_path=str(tmp_path / "missing.json"),
            timeout_seconds=20.0,
        ),
        NullFinancialAspectClient,
    )
    bad = tmp_path / "bad.json"
    bad.write_text('{"score_weight": [[1, 2]]}', encoding="utf-8")
    assert isinstance(
        build_financial_aspect_model_port(
            base_url="http://192.0.2.105:8080",
            api_key="",
            score_head_path=str(bad),
            timeout_seconds=20.0,
        ),
        NullFinancialAspectClient,
    )
    assert isinstance(
        build_financial_aspect_model_port(
            base_url="file:///etc/passwd",
            api_key="",
            score_head_path=str(bad),
            timeout_seconds=20.0,
        ),
        NullFinancialAspectClient,
    )
    with pytest.raises(ValueError, match="non-finite"):
        project_score_head([float("nan")] * 5120, [[0.0] * 5120] * 3, [0.0, 0.0, 0.0])


def test_finsentqwen_clamps_http_timeout_to_analysis_budget(tmp_path: Path, monkeypatch: Any) -> None:
    import time

    head_path = _write_score_head(tmp_path)
    seen: list[float] = []

    def fake_urlopen(req: Any, timeout: float = 0) -> _FakeHttpResponse:
        del req
        seen.append(timeout)
        return _FakeHttpResponse(json.dumps({"tokens": [1]}).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = HttpFinSentQwenLlamaClient(
        base_url="http://127.0.0.1:8080",
        score_head_path=head_path,
        timeout_seconds=20.0,
    )
    token = bind_ai_deadline(time.monotonic() + 1.2)
    try:
        client.score_passage(company="AgroRB", passage_text="s")
    finally:
        reset_ai_deadline(token)
    assert seen
    assert all(0.1 <= value <= 1.2 for value in seen)


def test_finsentqwen_budget_exhaustion_does_not_trip_circuit(tmp_path: Path, monkeypatch: Any) -> None:
    import time

    head_path = _write_score_head(tmp_path)
    calls = 0

    def fake_urlopen(req: Any, timeout: float = 0) -> None:
        nonlocal calls
        del req, timeout
        calls += 1
        raise AssertionError("urlopen should not run after the budget expires")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = HttpFinSentQwenLlamaClient(
        base_url="http://127.0.0.1:8080",
        score_head_path=head_path,
        circuit_cooldown_seconds=60.0,
    )
    token = bind_ai_deadline(time.monotonic() - 0.01)
    try:
        assert client.score_passage(company="AgroRB", passage_text="s") is None
    finally:
        reset_ai_deadline(token)
    assert calls == 0

    def later_urlopen(req: Any, timeout: float = 0) -> None:
        nonlocal calls
        del req, timeout
        calls += 1
        raise URLError("timeout")

    monkeypatch.setattr("urllib.request.urlopen", later_urlopen)
    assert client.score_passage(company="AgroRB", passage_text="s") is None
    assert calls == 1
