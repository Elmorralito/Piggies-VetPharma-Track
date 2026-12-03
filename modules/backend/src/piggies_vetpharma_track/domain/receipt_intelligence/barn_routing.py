"""Route a receipt line's feed stage to the barns that run that stage.

Production stage codes are admin-defined per tenant, so the feed vocabulary (``prebaiting``, ``nursery``, …)
is matched by normalized code equality, never by a fixed list. A line with no stage, or a stage no barn
runs, routes nowhere and the reviewer picks the barn. Callers pass each barn's effective stage: a barn
that inherits its stage from its site or barn parent is passed with the inherited code.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class BarnStage:
    """A barn and the production stage code it runs (effective, after inheritance)."""

    barn_id: UUID
    production_stage_code: str | None


def normalize_stage_code(code: str | None) -> str | None:
    """Trim and casefold a stage code. Blank or missing codes are None."""
    if code is None:
        return None
    folded = code.strip().casefold()
    return folded or None


def barns_for_stage(stage_code: str | None, barns: Iterable[BarnStage]) -> tuple[UUID, ...]:
    """Every barn whose stage matches ``stage_code``, in the order given. Empty when nothing matches."""
    wanted = normalize_stage_code(stage_code)
    if wanted is None:
        return ()
    return tuple(barn.barn_id for barn in barns if normalize_stage_code(barn.production_stage_code) == wanted)
