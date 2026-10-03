"""SQLAlchemy adapter: reference products + inventory item catalog."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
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
from piggies_vetpharma_track.application.ports.reference_product import (
    CreateReferenceProductRequest,
    ReferenceProductMedical,
    ReferenceProductSnapshot,
)
from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASSES,
    STAGE_APPLICABILITIES,
    STORAGE_CONDITIONS,
)
from piggies_vetpharma_track.domain.catalog.errors import (
    DuplicateInventoryItemCodeError,
    DuplicateReferenceProductCodeError,
    InvalidCatalogPriceError,
    InvalidItemClassError,
    InvalidStageApplicabilityError,
    InvalidStorageConditionError,
    InventoryItemNotFoundError,
    MedicalAttributesRequiredError,
    ReferenceProductNotFoundError,
)
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.domain.procurement.errors import SupplierNotFoundError
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    FeedIngredient,
    InventoryItem,
    MedicalProduct,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import Supplier


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


def _product_medical(row: ReferenceProduct) -> ReferenceProductMedical | None:
    if row.item_class != ITEM_CLASS_MEDICAL_PRODUCT:
        return None
    assert row.requires_vfd is not None
    assert row.withdrawal_days is not None
    assert row.storage_condition is not None
    return ReferenceProductMedical(
        requires_vfd=row.requires_vfd,
        withdrawal_days=row.withdrawal_days,
        storage_condition=row.storage_condition,
        controlled_schedule=row.controlled_schedule,
        active_ingredient=row.active_ingredient,
    )


def _to_product(row: ReferenceProduct) -> ReferenceProductSnapshot:
    return ReferenceProductSnapshot(
        id=row.id,
        code=row.code,
        name=row.name,
        item_class=row.item_class,
        base_uom=row.base_uom,
        is_active=row.is_active,
        presentation=row.presentation,
        stage_applicability=row.stage_applicability,
        medical=_product_medical(row),
    )


def _to_summary(row: InventoryItem) -> InventoryItemSummary:
    return InventoryItemSummary(
        id=row.id,
        code=row.code,
        name=row.name,
        item_class=row.item_class,
        base_uom=row.base_uom,
        is_active=row.is_active,
        presentation=row.presentation,
        stage_applicability=row.stage_applicability,
        supplier_sku=row.supplier_sku,
        supplier_id=row.supplier_id,
        unit_price=row.unit_price,
        currency=row.currency,
        reference_product_id=row.reference_product_id,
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
            active_ingredient=mp.active_ingredient,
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
        presentation=row.presentation,
        stage_applicability=row.stage_applicability,
        supplier_sku=row.supplier_sku,
        supplier_id=row.supplier_id,
        unit_price=row.unit_price,
        currency=row.currency,
        reference_product_id=row.reference_product_id,
    )


class SqlAlchemyCatalogRepository:
    """Catalog list/get plus create and soft-deactivate writes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_products(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
    ) -> PageResult[ReferenceProductSnapshot]:
        """function list_products."""
        limit = page.clamped_limit()
        statement = select(ReferenceProduct).where(ReferenceProduct.tenant_id == tenant_id)
        if not include_inactive:
            statement = statement.where(ReferenceProduct.is_active.is_(True))
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_code = parts["code"]
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    ReferenceProduct.code > cursor_code,
                    and_(ReferenceProduct.code == cursor_code, ReferenceProduct.id > cursor_id),
                )
            )
        statement = statement.order_by(ReferenceProduct.code.asc(), ReferenceProduct.id.asc()).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = tuple(_to_product(row) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"code": last.code, "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)

    def get_product(self, *, tenant_id: UUID, product_id: UUID) -> ReferenceProductSnapshot:
        """function get_product."""
        row = self._load_product(tenant_id=tenant_id, product_id=product_id)
        if row is None:
            raise ReferenceProductNotFoundError()
        return _to_product(row)

    def create_product(
        self,
        *,
        tenant_id: UUID,
        request: CreateReferenceProductRequest,
    ) -> ReferenceProductSnapshot:
        """function create_product."""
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

        stage = _optional_text(request.stage_applicability)
        if stage is not None and stage not in STAGE_APPLICABILITIES:
            raise InvalidStageApplicabilityError(details={"stage_applicability": stage})

        requires_vfd = None
        withdrawal_days = None
        storage_condition = None
        controlled_schedule = None
        active_ingredient = None
        if request.medical is not None:
            storage = request.medical.storage_condition.strip()
            if storage not in STORAGE_CONDITIONS:
                raise InvalidStorageConditionError(details={"storage_condition": storage})
            requires_vfd = request.medical.requires_vfd
            withdrawal_days = request.medical.withdrawal_days
            storage_condition = storage
            schedule = request.medical.controlled_schedule
            controlled_schedule = schedule.strip() if schedule else None
            active_ingredient = _optional_text(request.medical.active_ingredient)

        product = ReferenceProduct(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=request.code.strip(),
            name=request.name.strip(),
            item_class=item_class,
            base_uom=request.base_uom.strip(),
            is_active=True,
            presentation=_optional_text(request.presentation),
            stage_applicability=stage,
            requires_vfd=requires_vfd,
            withdrawal_days=withdrawal_days,
            storage_condition=storage_condition,
            controlled_schedule=controlled_schedule,
            active_ingredient=active_ingredient,
        )
        self._session.add(product)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateReferenceProductCodeError(details={"code": request.code}) from exc
        return _to_product(product)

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
        items = tuple(_to_summary(row) for row in page_rows)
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

    def create_item(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        request: CreateInventoryItemRequest,
    ) -> InventoryItemDetail:
        """function create_item."""
        product = self._load_product(tenant_id=tenant_id, product_id=request.reference_product_id)
        if product is None or not product.is_active:
            raise ReferenceProductNotFoundError()

        unit_price = request.unit_price
        currency = _optional_text(request.currency)
        if currency is not None:
            currency = currency.upper()
        if (unit_price is None) != (currency is None):
            raise InvalidCatalogPriceError(
                details={
                    "unit_price": str(unit_price) if unit_price is not None else None,
                    "currency": currency,
                },
            )
        if unit_price is not None and unit_price < 0:
            raise InvalidCatalogPriceError(
                message="unit_price must be non-negative",
                details={"unit_price": str(unit_price)},
            )
        if currency is not None and (len(currency) != 3 or not currency.isalpha()):
            raise InvalidCatalogPriceError(
                message="currency must be a 3-letter ISO-4217 code",
                details={"currency": currency},
            )

        if request.supplier_id is not None:
            supplier = self._session.execute(
                select(Supplier.id).where(
                    Supplier.tenant_id == tenant_id,
                    Supplier.id == request.supplier_id,
                )
            ).scalar_one_or_none()
            if supplier is None:
                raise SupplierNotFoundError()

        item_id = uuid.uuid4()
        item_code = (request.code or "").strip()
        if not item_code:
            item_code = f"{product.code}-{str(item_id)[:8]}"
        item_name = (request.name or "").strip() or product.name
        item = InventoryItem(
            tenant_id=tenant_id,
            id=item_id,
            code=item_code,
            name=item_name,
            item_class=product.item_class,
            base_uom=product.base_uom,
            is_active=True,
            presentation=product.presentation,
            stage_applicability=product.stage_applicability,
            supplier_sku=_optional_text(request.supplier_sku),
            supplier_id=request.supplier_id,
            unit_price=unit_price,
            currency=currency,
            reference_product_id=product.id,
            created_by_user_id=request.created_by_user_id,
        )
        self._session.add(item)

        if product.item_class == ITEM_CLASS_FEED_INGREDIENT:
            self._session.add(
                FeedIngredient(
                    tenant_id=tenant_id,
                    id=item_id,
                    item_class=ITEM_CLASS_FEED_INGREDIENT,
                )
            )
        elif product.item_class == ITEM_CLASS_MEDICAL_PRODUCT:
            assert product.requires_vfd is not None
            assert product.withdrawal_days is not None
            assert product.storage_condition is not None
            self._session.add(
                MedicalProduct(
                    tenant_id=tenant_id,
                    id=item_id,
                    item_class=ITEM_CLASS_MEDICAL_PRODUCT,
                    requires_vfd=product.requires_vfd,
                    withdrawal_days=product.withdrawal_days,
                    storage_condition=product.storage_condition,
                    controlled_schedule=product.controlled_schedule,
                    active_ingredient=product.active_ingredient,
                )
            )

        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateInventoryItemCodeError(details={"code": item_code}) from exc

        loaded = self._load(tenant_id=tenant_id, item_id=item_id)
        assert loaded is not None
        return _to_detail(loaded)

    def deactivate_item(self, *, tenant_id: UUID, item_id: UUID) -> InventoryItemDetail:
        """function deactivate_item."""
        row = self._load(tenant_id=tenant_id, item_id=item_id)
        if row is None:
            raise InventoryItemNotFoundError()
        row.is_active = False
        if row.deleted_at is None:
            row.deleted_at = datetime.now(tz=UTC)
        self._session.flush()
        return _to_detail(row)

    def _load_product(self, *, tenant_id: UUID, product_id: UUID) -> ReferenceProduct | None:
        return self._session.execute(
            select(ReferenceProduct).where(
                ReferenceProduct.tenant_id == tenant_id,
                ReferenceProduct.id == product_id,
            )
        ).scalar_one_or_none()

    def _load(self, *, tenant_id: UUID, item_id: UUID) -> InventoryItem | None:
        return self._session.execute(
            select(InventoryItem)
            .where(InventoryItem.tenant_id == tenant_id, InventoryItem.id == item_id)
            .options(
                selectinload(InventoryItem.medical_product),
                selectinload(InventoryItem.feed_ingredient),
            )
        ).scalar_one_or_none()


SqlAlchemyCatalogQuery = SqlAlchemyCatalogRepository
