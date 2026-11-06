"""SQLAlchemy store for entity custom codes."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.infrastructure.persistence.models.custom_code import EntityCustomCode


class SqlAlchemyCustomCodeRepository:
    """Custom codes keyed by (tenant, entity type, entity id)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_type(self, *, tenant_id: UUID, entity_type: str) -> dict[UUID, str]:
        """Return entity id to custom code."""
        rows = self._session.execute(
            select(EntityCustomCode.entity_id, EntityCustomCode.custom_code).where(
                EntityCustomCode.tenant_id == tenant_id,
                EntityCustomCode.entity_type == entity_type,
            )
        ).all()
        return {entity_id: code for entity_id, code in rows}

    def set_code(
        self,
        *,
        tenant_id: UUID,
        entity_type: str,
        entity_id: UUID,
        custom_code: str | None,
    ) -> None:
        """Upsert the code, or delete the row when ``custom_code`` is None."""
        row = self._session.get(EntityCustomCode, (tenant_id, entity_type, entity_id))
        if custom_code is None:
            if row is not None:
                self._session.execute(
                    delete(EntityCustomCode).where(
                        EntityCustomCode.tenant_id == tenant_id,
                        EntityCustomCode.entity_type == entity_type,
                        EntityCustomCode.entity_id == entity_id,
                    )
                )
            return
        if row is None:
            self._session.add(
                EntityCustomCode(
                    tenant_id=tenant_id,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    custom_code=custom_code,
                )
            )
            return
        row.custom_code = custom_code
