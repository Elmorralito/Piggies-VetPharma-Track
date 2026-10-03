"""SQLAlchemy adapter for inventory item catalog reads and soft-deactivation."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem


class SqlAlchemyInventoryItemRepository:
    """Tenant-scoped inventory item access with active-list defaults (FR-2.4)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_tenant(
        self,
        *,
        tenant_id: UUID,
        include_inactive: bool = False,
    ) -> tuple[InventoryItem, ...]:
        """Return items for a tenant.

        By default only ``is_active`` rows are returned so dropdowns and
        operational lists cannot resurrect discontinued products. Pass
        ``include_inactive=True`` for admin or audit listings.
        """
        statement = select(InventoryItem).where(InventoryItem.tenant_id == tenant_id)
        if not include_inactive:
            statement = statement.where(InventoryItem.is_active.is_(True))
        statement = statement.order_by(InventoryItem.code)
        rows = self._session.execute(statement).scalars().all()
        return tuple(rows)

    def get(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
    ) -> InventoryItem | None:
        """Load one item by id regardless of ``is_active`` (audit / historical stock)."""
        return self._session.get(InventoryItem, (tenant_id, item_id))

    def deactivate(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
    ) -> InventoryItem | None:
        """Soft-deactivate an item. Returns ``None`` when the row is missing."""
        item = self.get(tenant_id=tenant_id, item_id=item_id)
        if item is None:
            return None
        item.is_active = False
        if item.deleted_at is None:
            item.deleted_at = datetime.now(tz=UTC)
        self._session.flush()
        return item
