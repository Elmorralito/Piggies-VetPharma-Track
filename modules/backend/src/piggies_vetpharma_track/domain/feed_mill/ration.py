"""Ration inclusion rules (FR-2.5)."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from piggies_vetpharma_track.domain.feed_mill.errors import InclusionTotalMismatchError

# Approved constraint for a version: sum of ration_line.pct_inclusion must equal this.
APPROVED_INCLUSION_TOTAL = Decimal("100")


def assert_inclusion_total(percentages: Iterable[Decimal]) -> None:
    """Require ration line percentages to sum exactly to ``APPROVED_INCLUSION_TOTAL``."""
    total = sum(percentages, start=Decimal("0"))
    if total != APPROVED_INCLUSION_TOTAL:
        raise InclusionTotalMismatchError(
            details={
                "expected": str(APPROVED_INCLUSION_TOTAL),
                "actual": str(total),
            },
        )
