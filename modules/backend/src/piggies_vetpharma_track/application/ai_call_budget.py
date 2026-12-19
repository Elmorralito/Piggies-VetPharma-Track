"""Wall-clock budget shared by Insights AI HTTP clients on one request."""

from __future__ import annotations

import time
from contextvars import ContextVar, Token

_DEADLINE: ContextVar[float | None] = ContextVar("insights_ai_deadline", default=None)
_MIN_TIMEOUT_SECONDS = 0.1


class AnalysisBudgetExhausted(TimeoutError):
    """Raised when a model HTTP call would start after the analysis wall budget."""


def bind_ai_deadline(deadline_monotonic: float) -> Token[float | None]:
    """Publish the monotonic deadline for this analysis request and worker threads."""
    return _DEADLINE.set(deadline_monotonic)


def reset_ai_deadline(token: Token[float | None]) -> None:
    """Restore the previous deadline binding."""
    _DEADLINE.reset(token)


def remaining_timeout(configured_seconds: float) -> float:
    """Clamp a client timeout to the remaining analysis budget.

    Returns ``configured_seconds`` when no budget is bound. Raises
    ``AnalysisBudgetExhausted`` when the bound deadline has already passed.
    """
    deadline = _DEADLINE.get()
    if deadline is None:
        return configured_seconds
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise AnalysisBudgetExhausted("analysis wall budget exhausted")
    return max(_MIN_TIMEOUT_SECONDS, min(configured_seconds, remaining))
