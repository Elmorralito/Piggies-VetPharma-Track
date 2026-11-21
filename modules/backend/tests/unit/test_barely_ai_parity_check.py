"""Unit tests for deploy/scripts/barely_ai_parity_check.py wire contract and aspect parity."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from piggies_vetpharma_track.application.ports.financial_aspect_model import (
    ASPECTS as PORT_ASPECTS,
)
from piggies_vetpharma_track.application.ports.financial_aspect_model import (
    SENTIMENT_CLASSES,
)

SCRIPT_PATH = Path(__file__).resolve().parents[4] / "deploy" / "scripts" / "barely_ai_parity_check.py"


def _load_parity_module() -> Any:
    spec = importlib.util.spec_from_file_location("barely_ai_parity_check", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_parity_script_aspects_and_labels_match_domain_port() -> None:
    mod = _load_parity_module()
    assert mod.ASPECTS == PORT_ASPECTS
    assert mod.LABELS == SENTIMENT_CLASSES


def test_prefixes_and_projection_enforce_5120_dim_and_tolerance() -> None:
    mod = _load_parity_module()
    prefixes = mod._prefixes("AgroRB", "Strong feed conversion and steady veterinary supply.")
    assert len(prefixes) == len(PORT_ASPECTS)
    assert prefixes[0].endswith("Aspect: financial performance\nSignal:")
    assert prefixes[-1].endswith("Aspect: overall company sentiment\nSignal:")

    weight = [[0.0] * 5120 for _ in range(3)]
    bias = [1.0, 0.0, 0.0]
    probs = mod._project([0.0] * 5120, weight, bias)
    expected = {"positive": probs[0], "negative": probs[1], "no signal": probs[2]}
    delta = mod._compare_aspect(
        aspect="financial performance",
        row={"embedding": [[0.0] * 5120]},
        weight=weight,
        bias=bias,
        expected=expected,
        tolerance=1e-6,
    )
    assert delta == pytest.approx(0.0)

    with pytest.raises(RuntimeError, match="dim 3 != 5120"):
        mod._compare_aspect(
            aspect="financial performance",
            row={"embedding": [0.1, 0.2, 0.3]},
            weight=weight,
            bias=bias,
            expected=expected,
            tolerance=0.01,
        )


def test_fetch_embeddings_uses_native_last_token_output_indices(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_parity_module()
    calls: list[tuple[str, dict[str, Any]]] = []

    def _fake_post(url: str, key: str, payload: dict[str, Any]) -> Any:
        assert key == "test-key"
        calls.append((url, payload))
        if url.endswith("/tokenize"):
            return {"tokens": [10, 20, 30, 40]}
        if url.endswith("/embeddings"):
            return {"data": [{"embedding": [0.0] * 5120}]}
        raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr(mod, "_post", _fake_post)
    rows = mod._fetch_embeddings(base="http://172.16.0.105:8080/", key="test-key", prefixes=["p0", "p1"])
    assert len(rows) == 2
    assert calls[1] == (
        "http://172.16.0.105:8080/embeddings",
        {"content": ["p0"], "embd_normalize": -1, "output_indices": [3]},
    )
