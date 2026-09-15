"""SQLAlchemy adapter: paginated inventory catalog lists (FR-9.3)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.catalog_query import InventoryItemSummary
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem


class SqlAlchemyCatalogQuery:
    """Opaque cursor pages over inventory_item ordered by (code, id)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_items(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
    ) -> PageResult[InventoryItemSummary]:
        limit = page.clamped_limit()
        statement = select(InventoryItem).where(InventoryItem.tenant_id == tenant_id)
        if not include_inactive:
            statement = statement.where(InventoryItem.is_active.is_(True))

        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_code = parts["code"]
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    InventoryItem.code > cursor_code,
                    and_(InventoryItem.code == cursor_code, InventoryItem.id > cursor_id),
                )
            )

        statement = statement.order_by(InventoryItem.code.asc(), InventoryItem.id.asc()).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = tuple(
            InventoryItemSummary(
                id=row.id,
                code=row.code,
                name=row.name,
                item_class=row.item_class,
                base_uom=row.base_uom,
                is_active=row.is_active,
            )
            for row in page_rows
        )
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"code": last.code, "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)
