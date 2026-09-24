"""Unit coverage for stage_applicability vocabulary."""

from __future__ import annotations

from piggies_vetpharma_track.domain.catalog.stage_applicability import (
    STAGE_APPLICABILITIES,
    STAGE_APPLICABILITY_AMBOS,
    STAGE_APPLICABILITY_CEBA,
    STAGE_APPLICABILITY_CRIA,
)


def test_stage_applicability_vocabulary() -> None:
    assert (
        frozenset(
            {
                STAGE_APPLICABILITY_AMBOS,
                STAGE_APPLICABILITY_CEBA,
                STAGE_APPLICABILITY_CRIA,
            }
        )
        == STAGE_APPLICABILITIES
    )
