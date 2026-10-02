"""SQL helpers for structured global-search date filters."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from piggies_vetpharma_track.domain.search.filters import DateBound


def apply_date_bounds(
    stmt: Any,
    column: Any,
    bounds: Sequence[DateBound],
) -> Any:
    """AND each ``DateBound`` comparison onto ``stmt`` against ``column``."""
    for bound in bounds:
        if bound.op == ">=":
            stmt = stmt.where(column >= bound.instant)
        elif bound.op == "<=":
            stmt = stmt.where(column <= bound.instant)
        elif bound.op == ">":
            stmt = stmt.where(column > bound.instant)
        elif bound.op == "<":
            stmt = stmt.where(column < bound.instant)
        else:
            stmt = stmt.where(column == bound.instant)
    return stmt
