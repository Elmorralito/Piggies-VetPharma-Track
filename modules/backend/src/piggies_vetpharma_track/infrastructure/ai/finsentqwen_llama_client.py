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

from piggies_vetpharma_track.application.ai_call_budget import (
    AnalysisBudgetExhausted,
    remaining_timeout,
)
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
        root = base_url.rstrip("/")
        self._embeddings_url = f"{root}/embeddings"
        self._tokenize_url = f"{root}/tokenize"
        self._api_key = api_key.strip()
        self._timeout = timeout_seconds
        self._cooldown = circuit_cooldown_seconds
        self._score_weight, self._score_bias = _load_score_head(score_head_path)
        self._lock = threading.Lock()
        self._open_until = 0.0

    def _auth_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _post_json(self, url: str, payload: dict[str, Any]) -> Any:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=self._auth_headers(), method="POST")
        with urllib.request.urlopen(req, timeout=remaining_timeout(self._timeout)) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _last_token_index(self, text: str) -> int:
        decoded = self._post_json(self._tokenize_url, {"content": text})
        tokens = decoded.get("tokens") if isinstance(decoded, dict) else None
        if not isinstance(tokens, list) or not tokens:
            raise ValueError("tokenize returned no tokens")
        return len(tokens) - 1

    def _embed_last_token(self, text: str) -> list[float]:
        # pooling=none + no output_indices returns every token vector (MBs) and OOMs
        # the backend; output_indices=[last] matches coerce_embedding_vector(full)[-1].
        last_idx = self._last_token_index(text)
        rows = _embedding_rows(
            self._post_json(
                self._embeddings_url,
                {
                    "content": [text],
                    "embd_normalize": -1,
                    "output_indices": [last_idx],
                },
            )
        )
        if len(rows) != 1:
            raise ValueError("Expected 1 embedding entry")
        return coerce_embedding_vector(rows[0]["embedding"])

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

    def _score_vector(self, aspect: str, vec: list[float]) -> AspectScore:
        p_pos, p_neg, p_none = project_score_head(vec, self._score_weight, self._score_bias)
        triples: tuple[tuple[Literal["positive", "negative", "no signal"], Decimal], ...] = (
            (SENTIMENT_CLASSES[0], p_pos),
            (SENTIMENT_CLASSES[1], p_neg),
            (SENTIMENT_CLASSES[2], p_none),
        )
        winner, conf = max(triples, key=lambda pair: pair[1])
        return AspectScore(
            aspect=aspect,
            label=winner,
            prob_positive=p_pos,
            prob_negative=p_neg,
            prob_no_signal=p_none,
            confidence=conf,
        )

    def score_passage(
        self,
        *,
        company: str,
        passage_text: str,
    ) -> Mapping[str, AspectScore] | None:
        """Score 5 progressive prefixes via tokenize + last-token ``/embeddings``."""
        if self._circuit_is_open():
            return None

        prefixes = build_5_aspect_prefixes(company, passage_text)
        scores: Mapping[str, AspectScore] | None = None
        try:
            out: dict[str, AspectScore] = {}
            for aspect, prefix in zip(ASPECTS, prefixes, strict=True):
                vec = self._embed_last_token(prefix)
                out[aspect] = self._score_vector(aspect, vec)
        except HTTPError as exc:
            if exc.code >= 500:
                self._trip_circuit(f"http_{exc.code}")
            else:
                logger.warning("FinSentQwen-14B returned HTTP %s; degrading", exc.code)
        except AnalysisBudgetExhausted:
            logger.warning("FinSentQwen-14B skipped; analysis wall budget exhausted")
        except (URLError, TimeoutError, OSError) as exc:
            self._trip_circuit(type(exc).__name__)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            logger.warning("FinSentQwen-14B returned invalid embedding payload; degrading: %s", exc)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("FinSentQwen-14B scoring failed; degrading: %s", exc)
        else:
            self._reset_circuit()
            scores = out
        return scores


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
