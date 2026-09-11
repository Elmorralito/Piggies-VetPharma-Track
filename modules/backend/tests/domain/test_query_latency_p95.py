"""Unit tests for query latency p95 instrumentation."""

from __future__ import annotations

from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_query import (
    InMemoryQueryLatencyRecorder,
)


def test_p95_from_recorded_samples() -> None:
    recorder = InMemoryQueryLatencyRecorder()
    assert recorder.p95_ms() is None
    for duration in (10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0):
        recorder.record(query_name="stock_on_hand", duration_ms=duration)
    recorder.record(query_name="bin_contents", duration_ms=999.0)
    assert recorder.p95_ms(query_name="stock_on_hand") == 100.0
    assert recorder.p95_ms(query_name="bin_contents") == 999.0
