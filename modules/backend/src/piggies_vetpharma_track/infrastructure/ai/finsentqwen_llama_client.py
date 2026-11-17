"""FinSentQwen-14B llama.cpp embeddings client + 3x5120 linear score head with 60s circuit breaker."""

from __future__ import annotations

import json
import logging
import math
import threading
import time
import urllib.request
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from piggies_vetpharma_track.application.ports.financial_aspect_model import (
    ASPECTS,
    SENTIMENT_CLASSES,
    AspectScore,
    FinancialAspectModelPort,
)

logger = logging.getLogger(__name__)

_EXPECTED_HIDDEN_DIM = 5120
_EXPECTED_CLASSES = 3
_MAX_PASSAGE_CHARS = 2600
_CIRCUIT_COOLDOWN_SECONDS = 60.0


class NullFinancialAspectClient:
    """No-op adapter used when FinSentQwen is unconfigured or score-head JSON is absent."""

    def score_passage(  # pylint: disable=useless-return
        self,
        *,
        company: str,
        passage_text: str,
    ) -> Mapping[str, AspectScore] | None:
        """Always return ``None`` so callers degrade cleanly."""
        del company, passage_text
        return None


def _load_score_head(score_head_path: Path) -> tuple[list[list[float]], list[float]]:
    raw = json.loads(score_head_path.read_text(encoding="utf-8"))
    weight = raw["score_weight"]
    bias = raw.get("score_bias")
    if not isinstance(weight, list) or len(weight) != _EXPECTED_CLASSES:
        msg = f"score_weight must have {_EXPECTED_CLASSES} rows"
        raise ValueError(msg)
    validated_weight: list[list[float]] = []
    for row in weight:
        if not isinstance(row, list) or len(row) != _EXPECTED_HIDDEN_DIM:
            msg = f"Each score_weight row must have {_EXPECTED_HIDDEN_DIM} columns"
            raise ValueError(msg)
        floats = [float(v) for v in row]
        if not all(math.isfinite(v) for v in floats):
            msg = "score_weight contains non-finite values"
            raise ValueError(msg)
        validated_weight.append(floats)
    if bias is None:
        validated_bias = [0.0, 0.0, 0.0]
    else:
        if not isinstance(bias, list) or len(bias) != _EXPECTED_CLASSES:
            msg = f"score_bias must have length {_EXPECTED_CLASSES}"
            raise ValueError(msg)
        validated_bias = [float(v) for v in bias]
        if not all(math.isfinite(v) for v in validated_bias):
            msg = "score_bias contains non-finite values"
            raise ValueError(msg)
    return validated_weight, validated_bias


def build_5_aspect_prefixes(company: str, passage_text: str) -> list[str]:
    """Build the 5 progressive prefixes matching FinSentQwen-14B's training layout."""
    bounded = passage_text[:_MAX_PASSAGE_CHARS]
    running = f"Company: {company}\n\nPassage:\n{bounded}"
    prefixes: list[str] = []
    for aspect in ASPECTS:
        running = f"{running}\n\nAspect: {aspect}\nSignal:"
        prefixes.append(running)
    return prefixes


def coerce_embedding_vector(raw: Any) -> list[float]:
    """Normalize llama.cpp embedding payloads to one 5120-dim vector.

    ``--pooling last`` returns a flat ``list[float]``. ``--pooling none`` (lab VRAM
    profile) returns ``list[list[float]]`` (per-token); use the last token so the
    FinSentQwen score head sees the same hidden state as training.
    """
    if isinstance(raw, list) and raw and isinstance(raw[0], (list, tuple)):
        raw = raw[-1]
    if not isinstance(raw, list) or not raw:
        msg = "embedding must be a non-empty vector"
        raise ValueError(msg)
    return [float(x) for x in raw]


def project_score_head(
    hidden_vec: list[float],
    score_weight: list[list[float]],
    score_bias: list[float],
) -> tuple[Decimal, Decimal, Decimal]:
    """Compute ``softmax(W @ h + b)`` over a 5120-dim hidden vector."""
    if len(hidden_vec) != _EXPECTED_HIDDEN_DIM:
        msg = f"Expected embedding dim {_EXPECTED_HIDDEN_DIM}, got {len(hidden_vec)}"
        raise ValueError(msg)
    if not all(math.isfinite(h) for h in hidden_vec):
        msg = "Hidden vector contains non-finite values"
        raise ValueError(msg)
    logits: list[float] = []
    for row_idx in range(_EXPECTED_CLASSES):
        w_row = score_weight[row_idx]
        dot = sum(w * h for w, h in zip(w_row, hidden_vec, strict=True)) + score_bias[row_idx]
        logits.append(dot)
    max_logit = max(logits)
    exps = [math.exp(x - max_logit) for x in logits]
    total = sum(exps)
    probs = [Decimal(f"{(e / total):.4f}") for e in exps]
    return probs[0], probs[1], probs[2]


def _embedding_rows(decoded: Any) -> list[dict[str, Any]]:
    """Accept native ``/embeddings`` array or OAI ``{\"data\": [...]}`` wrapper."""
    if isinstance(decoded, dict):
        decoded = decoded.get("data", decoded)
    if not isinstance(decoded, list):
        raise ValueError("Expected embedding list")
    rows: list[dict[str, Any]] = []
    for item in decoded:
        if not isinstance(item, dict):
            raise ValueError("Expected embedding objects")
        rows.append(item)
    return rows


class HttpFinSentQwenLlamaClient:  # pylint: disable=too-many-instance-attributes
    """Stdlib ``urllib`` client for native ``POST /embeddings`` + exported ``3x5120`` score head.

    Lab llama.cpp uses ``--pooling none`` (GTX 1050). OpenAI-compat ``/v1/embeddings``
    rejects that mode; native ``/embeddings`` returns per-token vectors.
    """

    def __init__(
        self,
        *,
        base_url: str,
        score_head_path: Path,
        api_key: str = "",
        timeout_seconds: float = 20.0,
        circuit_cooldown_seconds: float = _CIRCUIT_COOLDOWN_SECONDS,
    ) -> None:
        self._endpoint = f"{base_url.rstrip('/')}/embeddings"
        self._api_key = api_key.strip()
        self._timeout = timeout_seconds
        self._cooldown = circuit_cooldown_seconds
        self._score_weight, self._score_bias = _load_score_head(score_head_path)
        self._lock = threading.Lock()
        self._open_until = 0.0

    def _circuit_is_open(self) -> bool:
        with self._lock:
            return time.monotonic() < self._open_until

    def _trip_circuit(self, reason: str) -> None:
        with self._lock:
            self._open_until = time.monotonic() + self._cooldown
        logger.warning("FinSentQwen-14B circuit breaker opened for %.0fs (%s)", self._cooldown, reason)

    def _reset_circuit(self) -> None:
        with self._lock:
            self._open_until = 0.0

    def _decode_aspect_scores(self, raw_body: str) -> dict[str, AspectScore]:
        data = _embedding_rows(json.loads(raw_body))
        if len(data) != len(ASPECTS):
            raise ValueError("Expected 5 embedding entries")
        ordered = sorted(data, key=lambda row: int(row["index"]))
        out: dict[str, AspectScore] = {}
        for aspect, row in zip(ASPECTS, ordered, strict=True):
            vec = coerce_embedding_vector(row["embedding"])
            p_pos, p_neg, p_none = project_score_head(vec, self._score_weight, self._score_bias)
            triples: tuple[tuple[Literal["positive", "negative", "no signal"], Decimal], ...] = (
                (SENTIMENT_CLASSES[0], p_pos),
                (SENTIMENT_CLASSES[1], p_neg),
                (SENTIMENT_CLASSES[2], p_none),
            )
            winner, conf = max(triples, key=lambda pair: pair[1])
            out[aspect] = AspectScore(
                aspect=aspect,
                label=winner,
                prob_positive=p_pos,
                prob_negative=p_neg,
                prob_no_signal=p_none,
                confidence=conf,
            )
        return out

    def score_passage(
        self,
        *,
        company: str,
        passage_text: str,
    ) -> Mapping[str, AspectScore] | None:
        """Send 5 progressive aspect prefixes in one native ``/embeddings`` call."""
        if self._circuit_is_open():
            return None

        prefixes = build_5_aspect_prefixes(company, passage_text)
        # Native ``content`` + embd_normalize=-1: raw hidden states for the
        # unnormalized 3x5120 score head (llama.cpp defaults to L2 normalize=2).
        body = json.dumps(
            {
                "content": prefixes,
                "embd_normalize": -1,
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        req = urllib.request.Request(self._endpoint, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw_body = resp.read().decode("utf-8")
        except HTTPError as exc:
            if exc.code >= 500:
                self._trip_circuit(f"http_{exc.code}")
            else:
                logger.warning("FinSentQwen-14B returned HTTP %s; degrading", exc.code)
            return None
        except (URLError, TimeoutError, OSError) as exc:
            self._trip_circuit(type(exc).__name__)
            return None

        try:
            out = self._decode_aspect_scores(raw_body)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            logger.warning("FinSentQwen-14B returned invalid embedding payload; degrading: %s", exc)
            return None

        self._reset_circuit()
        return out


def build_financial_aspect_model_port(
    *,
    base_url: str,
    api_key: str,
    score_head_path: str,
    timeout_seconds: float,
) -> FinancialAspectModelPort:
    """Bind ``HttpFinSentQwenLlamaClient`` or non-fatally fall back to ``NullFinancialAspectClient``."""
    cleaned_url = base_url.strip()
    cleaned_path = score_head_path.strip()
    if not cleaned_url or not cleaned_path:
        logger.info("FinSentQwen URL or score head path unset; binding NullFinancialAspectClient")
        return NullFinancialAspectClient()
    parsed = urlsplit(cleaned_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        logger.warning("FinSentQwen URL has invalid scheme/host (%s); binding NullFinancialAspectClient", cleaned_url)
        return NullFinancialAspectClient()
    path = Path(cleaned_path)
    if not path.is_file():
        logger.warning("FinSentQwen score head file missing at %s; binding NullFinancialAspectClient", path)
        return NullFinancialAspectClient()
    try:
        return HttpFinSentQwenLlamaClient(
            base_url=cleaned_url,
            score_head_path=path,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
        )
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load FinSentQwen score head (%s); binding NullFinancialAspectClient", exc)
        return NullFinancialAspectClient()
