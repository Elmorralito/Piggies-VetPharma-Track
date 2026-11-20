"""Stamp repair constants for the over-long draft 0099 revision id."""

from __future__ import annotations

from piggies_vetpharma_track.infrastructure.persistence.alembic_stamp_repair import (
    LEGACY_0099_FULL,
    LEGACY_0099_TRUNC,
    PREV_0098,
    SHIPPED_0099,
)


def test_legacy_0099_ids_fit_documented_constraints() -> None:
    assert len(LEGACY_0099_FULL) == 39
    assert len(LEGACY_0099_TRUNC) == 32
    assert LEGACY_0099_FULL[:32] == LEGACY_0099_TRUNC
    assert len(SHIPPED_0099) <= 32
    assert len(PREV_0098) <= 32
    assert SHIPPED_0099 == "0099_po_meta_correction"
