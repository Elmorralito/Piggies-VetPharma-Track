"""Production-stage applicability tags used on CEBA medication worksheets."""

from __future__ import annotations

STAGE_APPLICABILITY_AMBOS = "ambos"
STAGE_APPLICABILITY_CEBA = "ceba"
STAGE_APPLICABILITY_CRIA = "cria"

STAGE_APPLICABILITIES: frozenset[str] = frozenset(
    {
        STAGE_APPLICABILITY_AMBOS,
        STAGE_APPLICABILITY_CEBA,
        STAGE_APPLICABILITY_CRIA,
    }
)
