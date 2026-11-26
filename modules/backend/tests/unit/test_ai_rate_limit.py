"""Unit tests for AI inference sliding-window throttle."""

from __future__ import annotations

from piggies_vetpharma_track.presentation.api.auth_rate_limit import (
    allow_ai_inference_attempt,
    reset_auth_rate_limits_for_tests,
)


def test_ai_inference_budget_allows_then_blocks() -> None:
    reset_auth_rate_limits_for_tests()
    key = "ai:insights-triage:tenant:user:127.0.0.1"
    for _ in range(12):
        assert allow_ai_inference_attempt(key) is True
    assert allow_ai_inference_attempt(key) is False
    reset_auth_rate_limits_for_tests()
    assert allow_ai_inference_attempt(key) is True
