"""Unit tests for opaque cursors and scan headroom (FR-9.3 / NFR-2.3)."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.scan_headroom import evaluate_scan_headroom


def test_cursor_round_trip() -> None:
    token = encode_cursor({"code": "ABC", "id": "11111111-1111-1111-1111-111111111111"})
    assert decode_cursor(token) == {
        "code": "ABC",
        "id": "11111111-1111-1111-1111-111111111111",
    }


def test_cursor_rejects_garbage() -> None:
    with pytest.raises(CursorDecodeError):
        decode_cursor("%%%not-a-cursor%%%")


def test_scan_headroom_meets_fifty_percent_target() -> None:
    ok = evaluate_scan_headroom(duration_seconds=100.0, interval_seconds=3600.0)
    assert ok.meets_target
    assert ok.headroom_ratio > 0.5

    miss = evaluate_scan_headroom(duration_seconds=2000.0, interval_seconds=3600.0)
    assert not miss.meets_target
