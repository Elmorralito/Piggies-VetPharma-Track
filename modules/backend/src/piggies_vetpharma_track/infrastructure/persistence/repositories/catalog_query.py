"""SQLAlchemy adapter: paginated catalog reads and item create/deactivate."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.catalog_query import (
    CreateInventoryItemRequest,
    InventoryItemDetail,
    InventoryItemSummary,
    MedicalProductAttributes,
)
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASSES,
    STORAGE_CONDITIONS,
)
from piggies_vetpharma_track.domain.catalog.errors import (
    DuplicateInventoryItemCodeError,
    InvalidItemClassError,
    InvalidStorageConditionError,
    InventoryItemNotFoundError,
    MedicalAttributesRequiredError,
)
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    FeedIngredient,
    InventoryItem,
    MedicalProduct,
)


def _to_detail(row: InventoryItem) -> InventoryItemDetail:
    medical = None
    if row.medical_product is not None:
        mp = row.medical_product
        medical = MedicalProductAttributes(
            requires_vfd=mp.requires_vfd,
            withdrawal_days=mp.withdrawal_days,
            storage_condition=mp.storage_condition,
            controlled_schedule=mp.controlled_schedule,
        )
    return InventoryItemDetail(
        id=row.id,
        code=row.code,
        name=row.name,
        item_class=row.item_class,
        base_uom=row.base_uom,
        is_active=row.is_active,
        medical=medical,
        is_feed_ingredient=row.feed_ingredient is not None,
    )


class SqlAlchemyCatalogRepository:
    """Catalog list/get plus create and soft-deactivate writes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_items(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
    ) -> PageResult[InventoryItemSummary]:
        """function list_items."""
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

    def get_item(self, *, tenant_id: UUID, item_id: UUID) -> InventoryItemDetail:
        """function get_item."""
        row = self._load(tenant_id=tenant_id, item_id=item_id)
        if row is None:
            raise InventoryItemNotFoundError()
        return _to_detail(row)

    def create_item(
        self,
        *,
        tenant_id: UUID,
        request: CreateInventoryItemRequest,
    ) -> InventoryItemDetail:
        """function create_item."""
        item_class = request.item_class.strip()
        if item_class not in ITEM_CLASSES:
            raise InvalidItemClassError(details={"item_class": item_class})
        if item_class == ITEM_CLASS_MEDICAL_PRODUCT and request.medical is None:
            raise MedicalAttributesRequiredError()
        if item_class != ITEM_CLASS_MEDICAL_PRODUCT and request.medical is not None:
            raise InvalidItemClassError(
                message="medical attributes are only valid for medical_product",
                details={"item_class": item_class},
            )

        item_id = uuid.uuid4()
        item = InventoryItem(
            tenant_id=tenant_id,
            id=item_id,
            code=request.code.strip(),
            name=request.name.strip(),
            item_class=item_class,
            base_uom=request.base_uom.strip(),
            is_active=True,
        )
        self._session.add(item)

        if item_class == ITEM_CLASS_FEED_INGREDIENT:
            self._session.add(
                FeedIngredient(
                    tenant_id=tenant_id,
                    id=item_id,
                    item_class=ITEM_CLASS_FEED_INGREDIENT,
                )
            )
        elif item_class == ITEM_CLASS_MEDICAL_PRODUCT:
            assert request.medical is not None
            storage = request.medical.storage_condition.strip()
            if storage not in STORAGE_CONDITIONS:
                raise InvalidStorageConditionError(details={"storage_condition": storage})
            schedule = request.medical.controlled_schedule
            self._session.add(
                MedicalProduct(
                    tenant_id=tenant_id,
                    id=item_id,
                    item_class=ITEM_CLASS_MEDICAL_PRODUCT,
                    requires_vfd=request.medical.requires_vfd,
                    withdrawal_days=request.medical.withdrawal_days,
                    storage_condition=storage,
                    controlled_schedule=schedule.strip() if schedule else None,
                )
            )

        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateInventoryItemCodeError(details={"code": request.code}) from exc

        loaded = self._load(tenant_id=tenant_id, item_id=item_id)
        assert loaded is not None
        return _to_detail(loaded)

    def deactivate_item(self, *, tenant_id: UUID, item_id: UUID) -> InventoryItemDetail:
        """function deactivate_item."""
        row = self._load(tenant_id=tenant_id, item_id=item_id)
        if row is None:
            raise InventoryItemNotFoundError()
        row.is_active = False
        self._session.flush()
        return _to_detail(row)

    def _load(self, *, tenant_id: UUID, item_id: UUID) -> InventoryItem | None:
        return self._session.execute(
            select(InventoryItem)
            .where(InventoryItem.tenant_id == tenant_id, InventoryItem.id == item_id)
            .options(
                selectinload(InventoryItem.medical_product),
                selectinload(InventoryItem.feed_ingredient),
            )
        ).scalar_one_or_none()


# Keep the historical query class name as an alias for deps wiring.
SqlAlchemyCatalogQuery = SqlAlchemyCatalogRepository
