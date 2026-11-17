"""Kev-0.8B System One HTTP client with 60s circuit breaker and null fallback."""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    ChoiceQuestion,
    DecisionModelPort,
    NoulAnswer,
    NoulQuestion,
    ScoreAnswer,
    ScoreQuestion,
    SystemOneAnswer,
    SystemOneQuestion,
    SystemOneResponse,
)

logger = logging.getLogger(__name__)

_CIRCUIT_COOLDOWN_SECONDS = 60.0
_DEFAULT_MODEL = "kev-latest"


class NullDecisionClient:
    """No-op adapter used when Kev is unconfigured or disabled in tests."""

    def evaluate(  # pylint: disable=useless-return
        self,
        *,
        state: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        """Always return ``None`` so callers use deterministic Piggies rules."""
        del state, questions
        return None


def _serialize_question(question: SystemOneQuestion) -> dict[str, Any]:
    if isinstance(question, ChoiceQuestion):
        return {
            "type": "choice",
            "instructions": question.instructions,
            "criteria": dict(question.criteria),
        }
    if isinstance(question, NoulQuestion):
        return {"type": "noul", "instructions": question.instructions}
    # Score requires criteria as an ordered array (Kev OpenAPI Score schema).
    return {
        "type": "score",
        "instructions": question.instructions,
        "criteria": list(question.criteria),
    }


def _to_decimal(value: Any) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        msg = f"Invalid numeric answer from Kev: {value!r}"
        raise ValueError(msg) from exc
    if not parsed.is_finite():
        msg = f"Non-finite numeric answer from Kev: {value!r}"
        raise ValueError(msg)
    return parsed


def _parse_answers(
    questions: Mapping[str, SystemOneQuestion],
    raw_answers: Mapping[str, Any],
) -> dict[str, SystemOneAnswer]:
    parsed: dict[str, SystemOneAnswer] = {}
    for key, question in questions.items():
        raw = raw_answers.get(key)
        if not isinstance(raw, Mapping):
            continue
        if isinstance(question, ChoiceQuestion):
            choice = raw.get("choice")
            if not isinstance(choice, str) or choice not in question.criteria:
                continue
            raw_probs = raw.get("probabilities")
            probs: dict[str, Decimal] = {}
            if isinstance(raw_probs, Mapping):
                for opt, prob in raw_probs.items():
                    if isinstance(opt, str):
                        probs[opt] = _to_decimal(prob)
            confidence = _to_decimal(raw.get("confidence", probs.get(choice, "0")))
            parsed[key] = ChoiceAnswer(choice=choice, confidence=confidence, probabilities=probs)
        elif isinstance(question, NoulQuestion):
            if "noul" in raw:
                parsed[key] = NoulAnswer(noul=_to_decimal(raw["noul"]))
        elif isinstance(question, ScoreQuestion) and "score" in raw:
            parsed[key] = ScoreAnswer(score=_to_decimal(raw["score"]))
    return parsed


class HttpKevDecisionClient:
    """Stdlib ``urllib`` client for ``POST /v1/systemone`` with a 60s circuit breaker."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        timeout_seconds: float = 8.0,
        circuit_cooldown_seconds: float = _CIRCUIT_COOLDOWN_SECONDS,
    ) -> None:
        self._endpoint = f"{base_url.rstrip('/')}/v1/systemone"
        self._api_key = api_key.strip()
        self._timeout = timeout_seconds
        self._cooldown = circuit_cooldown_seconds
        self._lock = threading.Lock()
        self._open_until = 0.0

    def _circuit_is_open(self) -> bool:
        with self._lock:
            return time.monotonic() < self._open_until

    def _trip_circuit(self, reason: str) -> None:
        with self._lock:
            self._open_until = time.monotonic() + self._cooldown
        logger.warning("Kev-0.8B circuit breaker opened for %.0fs (%s)", self._cooldown, reason)

    def _reset_circuit(self) -> None:
        with self._lock:
            self._open_until = 0.0

    def evaluate(
        self,
        *,
        state: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        """Call ``/v1/systemone``; return ``None`` on circuit-open, timeout, HTTP error, or bad JSON."""
        if not questions or self._circuit_is_open():
            return None

        payload = {
            "state": state,
            "model": _DEFAULT_MODEL,
            "questions": {key: _serialize_question(question) for key, question in questions.items()},
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        req = urllib.request.Request(
            self._endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw_body = resp.read().decode("utf-8")
        except HTTPError as exc:
            if exc.code >= 500:
                self._trip_circuit(f"http_{exc.code}")
            else:
                logger.warning("Kev-0.8B returned HTTP %s; degrading to fallback", exc.code)
            return None
        except (URLError, TimeoutError, OSError) as exc:
            self._trip_circuit(type(exc).__name__)
            return None

        try:
            decoded = json.loads(raw_body)
            raw_answers = decoded["answers"]
            if not isinstance(raw_answers, Mapping):
                raise TypeError("answers must be a mapping")
            answers = _parse_answers(questions, raw_answers)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            logger.warning("Kev-0.8B returned malformed payload; degrading: %s", exc)
            return None

        if not answers:
            return None
        self._reset_circuit()
        model_name = str(decoded.get("model") or _DEFAULT_MODEL)
        return SystemOneResponse(model=model_name, answers=answers)


def build_decision_model_port(
    *,
    base_url: str,
    api_key: str,
    timeout_seconds: float,
) -> DecisionModelPort:
    """Bind ``HttpKevDecisionClient`` if configured with http(s), else ``NullDecisionClient``."""
    cleaned = base_url.strip()
    if not cleaned:
        logger.info("KEV_BASE_URL is blank; binding NullDecisionClient")
        return NullDecisionClient()
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        logger.warning("KEV_BASE_URL has invalid scheme/host (%s); binding NullDecisionClient", cleaned)
        return NullDecisionClient()
    return HttpKevDecisionClient(
        base_url=cleaned,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
    )
