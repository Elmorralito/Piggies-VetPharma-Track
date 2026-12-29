#!/usr/bin/env python3
"""Compare FinSentQwen llama.cpp embeddings+score-head vs a reference JSON of probs.

Usage (no secrets printed):
  FINSENTQWEN_API_KEY=… FINSENTQWEN_BASE_URL=http://barely-ai.example.internal:8080 \\
  SCORE_HEAD_FILE=/path/finsentqwen-score-head.json \\
  REFERENCE_JSON=/path/parity-reference.json \\
  python3 deploy/scripts/barely_ai_parity_check.py

REFERENCE_JSON format:
  {"company": "…", "passage": "…", "aspects": {"financial performance": {"positive": 0.1, …}, …}}

Exit 0 when every class probability is within TOLERANCE (default 0.01).
"""

from __future__ import annotations

import json
import math
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

ASPECTS = (
    "financial performance",
    "demand and commercial traction",
    "operations, supply, and capacity",
    "outlook and expectations",
    "overall company sentiment",
)
LABELS = ("positive", "negative", "no signal")


def _softmax(logits: list[float]) -> list[float]:
    peak = max(logits)
    exps = [math.exp(value - peak) for value in logits]
    total = sum(exps)
    return [value / total for value in exps]


def _coerce(raw: object) -> list[float]:
    if isinstance(raw, list) and raw and isinstance(raw[0], (list, tuple)):
        raw = raw[-1]
    if not isinstance(raw, list):
        raise TypeError("embedding must be a list")
    return [float(x) for x in raw]


def _prefixes(company: str, passage: str) -> list[str]:
    running = f"Company: {company}\n\nPassage:\n{passage[:2600]}"
    out: list[str] = []
    for aspect in ASPECTS:
        running = f"{running}\n\nAspect: {aspect}\nSignal:"
        out.append(running)
    return out


def _project(vec: list[float], weight: list[list[float]], bias: list[float]) -> list[float]:
    logits = [sum(w * h for w, h in zip(weight[cls], vec, strict=True)) + bias[cls] for cls in range(3)]
    return _softmax(logits)


def _post(url: str, key: str, payload: dict[str, Any]) -> Any:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_embeddings(*, base: str, key: str, prefixes: list[str]) -> list[dict[str, Any]]:
    # Native /embeddings + output_indices=[last] (OAI /v1/embeddings rejects pooling=none;
    # full per-token payloads are multi-MB and OOM the app).
    root = base.rstrip("/")
    rows: list[dict[str, Any]] = []
    for idx, prefix in enumerate(prefixes):
        tokens = _post(f"{root}/tokenize", key, {"content": prefix}).get("tokens") or []
        if not tokens:
            raise RuntimeError(f"tokenize empty for prefix {idx}")
        last = len(tokens) - 1
        payload = _post(
            f"{root}/embeddings",
            key,
            {"content": [prefix], "embd_normalize": -1, "output_indices": [last]},
        )
        data = payload["data"] if isinstance(payload, dict) else payload
        if not isinstance(data, list) or len(data) != 1:
            raise RuntimeError(f"expected 1 embedding for prefix {idx}")
        row = dict(data[0])
        row["index"] = idx
        rows.append(row)
    return rows


def _compare_aspect(
    *,
    aspect: str,
    row: dict[str, Any],
    weight: list[list[float]],
    bias: list[float],
    expected: dict[str, Any],
    tolerance: float,
) -> float:
    vec = _coerce(row["embedding"])
    if len(vec) != 5120:
        raise RuntimeError(f"{aspect}: dim {len(vec)} != 5120")
    probs = _project(vec, weight, bias)
    worst = 0.0
    for label, got in zip(LABELS, probs, strict=True):
        delta = abs(got - float(expected[label]))
        worst = max(worst, delta)
        if delta > tolerance:
            raise RuntimeError(
                f"FAIL {aspect}/{label}: got={got:.6f} ref={float(expected[label]):.6f} delta={delta:.6f} > {tolerance}"
            )
    return worst


def main() -> int:
    base = os.environ.get("FINSENTQWEN_BASE_URL", "")
    key = os.environ.get("FINSENTQWEN_API_KEY", "")
    head_path = Path(os.environ.get("SCORE_HEAD_FILE", ""))
    ref_path = Path(os.environ.get("REFERENCE_JSON", ""))
    tolerance = float(os.environ.get("TOLERANCE", "0.01"))
    if not base or not key or not head_path.is_file() or not ref_path.is_file():
        print(
            "Set FINSENTQWEN_BASE_URL, FINSENTQWEN_API_KEY, SCORE_HEAD_FILE, REFERENCE_JSON",
            file=sys.stderr,
        )
        return 2

    head = json.loads(head_path.read_text(encoding="utf-8"))
    weight: list[list[float]] = head["score_weight"]
    bias: list[float] = head.get("score_bias") or [0.0, 0.0, 0.0]
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    try:
        rows = _fetch_embeddings(
            base=base,
            key=key,
            prefixes=_prefixes(str(ref["company"]), str(ref["passage"])),
        )
        worst = 0.0
        for aspect, row in zip(ASPECTS, rows, strict=True):
            worst = max(
                worst,
                _compare_aspect(
                    aspect=aspect,
                    row=row,
                    weight=weight,
                    bias=bias,
                    expected=ref["aspects"][aspect],
                    tolerance=tolerance,
                ),
            )
    except (RuntimeError, KeyError, TypeError, ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"OK parity within {tolerance} (worst_delta={worst:.6f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
