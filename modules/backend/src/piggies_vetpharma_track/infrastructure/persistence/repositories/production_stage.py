"""SQLAlchemy adapter: tenant production stages."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piggies_vetpharma_track.domain.catalog.errors import (
    DuplicateProductionStageError,
    ProductionStageNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import ProductionStage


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


def _record(row: ProductionStage) -> ProductionStageRecord:
    return ProductionStageRecord(
        id=row.id,
        code=row.code,
        name=row.name,
        name_es=row.name_es,
        description=row.description,
        applies_to_all=row.applies_to_all,
        sort_order=row.sort_order,
        is_active=row.is_active,
    )


class SqlAlchemyProductionStageRepository:
    """List and edit the tenant stage catalog."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_stages(
        self,
        *,
        tenant_id: UUID,
        active_only: bool = False,
    ) -> tuple[ProductionStageRecord, ...]:
        """Stages ordered for dropdowns."""
        stmt = select(ProductionStage).where(ProductionStage.tenant_id == tenant_id)
        if active_only:
            stmt = stmt.where(ProductionStage.is_active.is_(True))
        stmt = stmt.order_by(ProductionStage.sort_order.asc(), ProductionStage.code.asc())
        return tuple(_record(row) for row in self._session.scalars(stmt).all())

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
        current = self.list_stages(tenant_id=tenant_id)
        sort_order = max((row.sort_order for row in current), default=-1) + 1
        row = ProductionStage(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=code,
            name=name,
            name_es=name_es,
            description=description,
            applies_to_all=applies_to_all,
            sort_order=sort_order,
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateProductionStageError(details={"code": code}) from exc
        return _record(row)

    def update_stage(  # pylint: disable=too-many-arguments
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
        row = self._session.scalar(
            select(ProductionStage).where(
                ProductionStage.tenant_id == tenant_id,
                ProductionStage.id == stage_id,
            )
        )
        if row is None:
            raise ProductionStageNotFoundError()
        if is_active is not None:
            row.is_active = is_active
        if name is not None:
            row.name = name
        if set_name_es:
            row.name_es = name_es
        if set_description:
            row.description = description
        if applies_to_all is not None:
            row.applies_to_all = applies_to_all
        self._session.flush()
        return _record(row)
