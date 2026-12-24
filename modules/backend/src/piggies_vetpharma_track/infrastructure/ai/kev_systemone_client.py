"""Kev-0.8B System One HTTP client with resilient circuit breaker and diagnostics."""

from __future__ import annotations

import json
import logging
import socket
import threading
import time
import urllib.request
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from piggies_vetpharma_track.application.ai_call_budget import (
    AnalysisBudgetExhausted,
    remaining_timeout,
)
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

_CIRCUIT_COOLDOWN_SECONDS = 20.0
_TIMEOUT_FAILURE_THRESHOLD = 3
_DEFAULT_MODEL = "kev-latest"


def _is_timeout_error(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, URLError):
        return isinstance(exc.reason, (TimeoutError, socket.timeout))
    return False


class NullDecisionClient:
    """No-op adapter used when Kev is unconfigured or disabled in tests."""

    last_failure_reason: str | None = "kev_unconfigured"

    def last_diagnostics(self) -> dict[str, Any]:
        """Return diagnostic metadata for the unconfigured Kev client."""
        return {
            "latency_ms": None,
            "http_status": None,
            "circuit_state": "unconfigured",
            "failure_reason": self.last_failure_reason,
        }

    def health_check(self) -> bool:
        """Unconfigured client is never ready."""
        return False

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


class _KevCircuitBreaker:
    """Thread-safe circuit breaker with timeout threshold and per-thread failure tracking."""

    def __init__(self, *, cooldown_seconds: float, timeout_threshold: int) -> None:
        self._cooldown = cooldown_seconds
        self._timeout_threshold = max(1, timeout_threshold)
        self._lock = threading.Lock()
        self._local = threading.local()
        self._open_until = 0.0
        self._consecutive_timeouts = 0

    @property
    def last_failure_reason(self) -> str | None:
        """Last failure code observed on the current thread (``None`` after success)."""
        reason = getattr(self._local, "last_failure_reason", None)
        return reason if isinstance(reason, str) else None

    def set_failure_reason(self, reason: str | None) -> None:
        """Record the latest failure code for the current thread without changing circuit state."""
        self._local.last_failure_reason = reason

    def is_open(self) -> bool:
        """Return True while the cooldown window is active."""
        with self._lock:
            return time.monotonic() < self._open_until

    def trip(self, reason: str) -> None:
        """Open the circuit immediately for hard transport or 5xx errors."""
        with self._lock:
            self._open_until = time.monotonic() + self._cooldown
            self._consecutive_timeouts = 0
        self._local.last_failure_reason = reason
        logger.warning("Kev-0.8B circuit breaker opened for %.0fs (%s)", self._cooldown, reason)

    def record_timeout(self) -> None:
        """Count a timeout and open the circuit only after consecutive threshold breaches."""
        with self._lock:
            self._consecutive_timeouts += 1
            count = self._consecutive_timeouts
            should_open = count >= self._timeout_threshold
            if should_open:
                self._open_until = time.monotonic() + self._cooldown
                self._consecutive_timeouts = 0
        self._local.last_failure_reason = "kev_timeout"
        if should_open:
            logger.warning(
                "Kev-0.8B circuit breaker opened for %.0fs after %d consecutive timeouts",
                self._cooldown,
                count,
            )
        else:
            logger.warning(
                "Kev-0.8B request timed out (%d/%d before circuit opens); degrading batch",
                count,
                self._timeout_threshold,
            )

    def reset(self) -> None:
        """Clear an open circuit and reset the consecutive timeout counter."""
        with self._lock:
            self._open_until = 0.0
            self._consecutive_timeouts = 0


class HttpKevDecisionClient:  # pylint: disable=too-many-instance-attributes
    """Stdlib ``urllib`` client for ``POST /v1/systemone`` with resilient circuit breaker."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        timeout_seconds: float = 8.0,
        circuit_cooldown_seconds: float = _CIRCUIT_COOLDOWN_SECONDS,
        timeout_failure_threshold: int = _TIMEOUT_FAILURE_THRESHOLD,
        max_concurrent: int = 1,
    ) -> None:
        self._endpoint = f"{base_url.rstrip('/')}/v1/systemone"
        self._health_endpoint = f"{base_url.rstrip('/')}/v1/models"
        self._api_key = api_key.strip()
        self._timeout = timeout_seconds
        self._concurrency = threading.BoundedSemaphore(max(1, max_concurrent))
        self._circuit = _KevCircuitBreaker(
            cooldown_seconds=circuit_cooldown_seconds,
            timeout_threshold=timeout_failure_threshold,
        )
        self._diag_lock = threading.Lock()
        self._last_latency_ms: float | None = None
        self._last_http_status: int | None = None
        self._last_failure_reason: str | None = None

    @property
    def last_failure_reason(self) -> str | None:
        """Last failure code observed on this client (``None`` after a successful call)."""
        return self._circuit.last_failure_reason

    def _set_last_diag(
        self,
        *,
        latency_ms: float | None = None,
        http_status: int | None = None,
        failure_reason: str | None = None,
    ) -> None:
        with self._diag_lock:
            self._last_latency_ms = latency_ms
            self._last_http_status = http_status
            self._last_failure_reason = failure_reason

    def last_diagnostics(self) -> dict[str, Any]:
        """Return diagnostics from the most recent Kev call (safe across worker threads)."""
        with self._diag_lock:
            latency_ms = self._last_latency_ms
            http_status = self._last_http_status
            failure_reason = self._last_failure_reason
        return {
            "latency_ms": latency_ms,
            "http_status": http_status,
            "circuit_state": "open" if self._circuit.is_open() else "closed",
            "failure_reason": failure_reason,
        }

    def health_check(self, *, timeout_seconds: float = 3.0) -> bool:
        """Probe ``GET /v1/models`` (Kev does not serve ``/v1/health``)."""
        headers = {"Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        req = urllib.request.Request(self._health_endpoint, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                return 200 <= int(getattr(resp, "status", 200)) < 300
        except HTTPError, URLError, TimeoutError, OSError:
            return False

    def reset_circuit(self) -> None:
        """Clear an open circuit (e.g. on explicit operator retry or after a healthy call)."""
        self._circuit.reset()

    def _post_raw(self, req: urllib.request.Request) -> str | None:
        http_status: int | None = None
        latency_ms: float | None = None
        with self._concurrency:
            if self._circuit.is_open():
                self._circuit.set_failure_reason("kev_circuit_open")
                self._set_last_diag(failure_reason="kev_circuit_open")
                return None
            t0 = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=remaining_timeout(self._timeout)) as resp:
                    http_status = int(getattr(resp, "status", 200))
                    return str(resp.read().decode("utf-8"))
            except AnalysisBudgetExhausted:
                self._circuit.set_failure_reason("kev_budget_exhausted")
                return None
            except UnicodeDecodeError as exc:
                self._circuit.set_failure_reason("kev_bad_payload")
                logger.warning("Kev-0.8B returned non-UTF-8 payload; degrading: %s", exc)
                return None
            except HTTPError as exc:
                http_status = int(exc.code)
                code_reason = f"kev_http_{exc.code}"
                if exc.code >= 500:
                    self._circuit.trip(code_reason)
                else:
                    self._circuit.set_failure_reason(code_reason)
                    logger.warning("Kev-0.8B returned HTTP %s; degrading to fallback", exc.code)
                return None
            except (URLError, TimeoutError, OSError) as exc:
                if _is_timeout_error(exc):
                    self._circuit.record_timeout()
                else:
                    self._circuit.trip("kev_conn_error")
                return None
            finally:
                latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
                self._set_last_diag(
                    latency_ms=latency_ms,
                    http_status=http_status,
                    failure_reason=self._circuit.last_failure_reason,
                )

    def _decode_response(
        self,
        raw_body: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        try:
            decoded = json.loads(raw_body)
            raw_answers = decoded["answers"]
            if not isinstance(raw_answers, Mapping):
                raise TypeError("answers must be a mapping")
            answers = _parse_answers(questions, raw_answers)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            self._circuit.set_failure_reason("kev_bad_payload")
            logger.warning("Kev-0.8B returned malformed payload; degrading: %s", exc)
            return None
        if not answers:
            self._circuit.set_failure_reason("kev_bad_payload")
            return None
        model_name = str(decoded.get("model") or _DEFAULT_MODEL)
        return SystemOneResponse(model=model_name, answers=answers)

    def evaluate(
        self,
        *,
        state: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        """Call ``/v1/systemone``; return ``None`` on circuit-open, timeout, HTTP error, or bad JSON."""
        if not questions:
            return None
        if self._circuit.is_open():
            self._circuit.set_failure_reason("kev_circuit_open")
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
        raw_body = self._post_raw(req)
        if raw_body is None:
            return None
        result = self._decode_response(raw_body, questions)
        if result is not None:
            self._circuit.reset()
            self._circuit.set_failure_reason(None)
        return result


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
