"""Regulated medical-product attribute vocabularies (FR-2.2).

Source ERD (Monica consolidated SIMS): ``storage_condition`` is a closed enum;
``controlled_schedule`` is free-form nullable text (not a controlled-substance
code list). Values live on ``medical_product`` so VFD gating and withdrawal
derivation read product facts from the database.
"""

from __future__ import annotations

STORAGE_CONDITION_AMBIENT = "ambient"
STORAGE_CONDITION_REFRIGERATED = "refrigerated"
STORAGE_CONDITION_FROZEN = "frozen"

STORAGE_CONDITIONS: frozenset[str] = frozenset(
    {
        STORAGE_CONDITION_AMBIENT,
        STORAGE_CONDITION_REFRIGERATED,
        STORAGE_CONDITION_FROZEN,
    }
)
