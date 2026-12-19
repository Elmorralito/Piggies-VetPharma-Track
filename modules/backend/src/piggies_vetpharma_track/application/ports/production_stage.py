"""Port for the tenant production-stage catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ProductionStageRecord:  # pylint: disable=too-many-instance-attributes
    """One tenant production stage."""

    id: UUID
    code: str
    name: str
    name_es: str | None
    description: str | None
    applies_to_all: bool
    sort_order: int
    is_active: bool


class ProductionStageRepository(Protocol):
    """List and edit stages. The caller owns the transaction."""

    def list_stages(
        self,
        *,
        tenant_id: UUID,
        active_only: bool = False,
    ) -> tuple[ProductionStageRecord, ...]:
        """Stages ordered for dropdowns."""

    def create_stage(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        name_es: str | None,
        description: str | None,
        applies_to_all: bool,
    ) -> ProductionStageRecord:
        """Append a stage. Code is unique per tenant."""

    def update_stage(  # noqa: PLR0913  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        stage_id: UUID,
        is_active: bool | None = None,
        name: str | None = None,
        name_es: str | None = None,
        set_name_es: bool = False,
        description: str | None = None,
        set_description: bool = False,
        applies_to_all: bool | None = None,
    ) -> ProductionStageRecord:
        """Update labels, the all-stages flag, or active state. Code stays put."""
