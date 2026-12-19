"""Unit tests for the Insights AI wall-clock HTTP budget."""

from __future__ import annotations

import time

import pytest

from piggies_vetpharma_track.application.ai_call_budget import (
    AnalysisBudgetExhausted,
    bind_ai_deadline,
    remaining_timeout,
    reset_ai_deadline,
)


def test_remaining_timeout_without_deadline_keeps_configured_value() -> None:
    assert remaining_timeout(8.0) == 8.0


def test_remaining_timeout_clamps_to_budget_and_raises_when_exhausted() -> None:
    token = bind_ai_deadline(time.monotonic() + 1.5)
    try:
        clamped = remaining_timeout(20.0)
        assert 0.1 <= clamped <= 1.5
    finally:
        reset_ai_deadline(token)

    token = bind_ai_deadline(time.monotonic() - 0.01)
    try:
        with pytest.raises(AnalysisBudgetExhausted):
            remaining_timeout(8.0)
    finally:
        reset_ai_deadline(token)
