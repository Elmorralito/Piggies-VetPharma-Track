"""SQLAlchemy adapter: reference products + inventory item catalog."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime
from typing import NoReturn
from uuid import UUID

from sqlalchemy import and_, func, or_, select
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
    UpdateReferenceProductRequest,
)
from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPERVISED_SUPPLY,
    ITEM_CLASSES,
    STORAGE_CONDITIONS,
)
from piggies_vetpharma_track.domain.catalog.errors import (
    DuplicateInventoryItemCodeError,
    DuplicateReferenceProductCodeError,
    DuplicateReferenceProductNameError,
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
from piggies_vetpharma_track.infrastructure.persistence.author_lookup import AuthorLabel, author_of, load_authors
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    FeedIngredient,
    InventoryItem,
    MedicalProduct,
    ProductionStage,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import Supplier


def _product_name(value: str) -> str:
    """Product and item names are stored upper case, so the same product reads the same everywhere."""
    return value.strip().upper()


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


def _assert_stage(
    session: Session,
    *,
    tenant_id: UUID,
    stage: str | None,
    current: str | None = None,
) -> None:
    """Active tenant stages only. An unchanged inactive code may stay."""
    if stage is None or stage == current:
        return
    row = session.scalar(
        select(ProductionStage).where(
            ProductionStage.tenant_id == tenant_id,
            ProductionStage.code == stage,
            ProductionStage.is_active.is_(True),
        )
    )
    if row is None:
        raise InvalidStageApplicabilityError(details={"stage_applicability": stage})


def _raise_duplicate_reference_product(
    exc: IntegrityError,
    *,
    code: str | None = None,
    name: str | None = None,
) -> NoReturn:
    """Map unique violations to code vs case-insensitive name errors."""
    orig = getattr(exc, "orig", None)
    diag = getattr(orig, "diag", None)
    constraint = str(getattr(diag, "constraint_name", None) or "")
    blob = f"{constraint} {orig or exc}".lower()
    if "lower_name" in blob or "uq_reference_product_tenant_id_lower_name" in blob:
        raise DuplicateReferenceProductNameError(details={"name": name}) from exc
    raise DuplicateReferenceProductCodeError(details={"code": code}) from exc


def _product_medical(row: ReferenceProduct) -> ReferenceProductMedical | None:
    if row.item_class == ITEM_CLASS_MEDICAL_PRODUCT:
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
    if row.item_class == ITEM_CLASS_SUPERVISED_SUPPLY:
        if row.requires_vfd is None and row.active_ingredient is None:
            return None
        return ReferenceProductMedical(
            requires_vfd=bool(row.requires_vfd),
            withdrawal_days=None,
            storage_condition=None,
            controlled_schedule=None,
            active_ingredient=row.active_ingredient,
        )
    return None


def _parse_medical_attrs(
    *,
    item_class: str,
    medical: ReferenceProductMedical | None,
) -> tuple[bool | None, int | None, str | None, str | None, str | None]:
    """Validate and unpack medical/supervised attrs for the given class."""
    if item_class == ITEM_CLASS_MEDICAL_PRODUCT:
        if medical is None:
            raise MedicalAttributesRequiredError()
        if medical.withdrawal_days is None or not medical.storage_condition:
            raise MedicalAttributesRequiredError(
                details={"missing": ["withdrawal_days", "storage_condition"]},
            )
        storage = medical.storage_condition.strip()
        if storage not in STORAGE_CONDITIONS:
            raise InvalidStorageConditionError(details={"storage_condition": storage})
        schedule = medical.controlled_schedule
        return (
            medical.requires_vfd,
            medical.withdrawal_days,
            storage,
            schedule.strip() if schedule else None,
            _optional_text(medical.active_ingredient),
        )

    if item_class == ITEM_CLASS_SUPERVISED_SUPPLY:
        if medical is None:
            return None, None, None, None, None
        if medical.withdrawal_days is not None or medical.storage_condition or medical.controlled_schedule:
            raise InvalidItemClassError(
                message=(
                    "supervised_supply only allows requires_vfd and active_ingredient (not withdrawal/storage/schedule)"
                ),
                details={"item_class": item_class},
            )
        return (
            medical.requires_vfd,
            None,
            None,
            None,
            _optional_text(medical.active_ingredient),
        )

    if medical is not None:
        raise InvalidItemClassError(
            message="medical attributes are only valid for medical_product or supervised_supply",
            details={"item_class": item_class},
        )
    return None, None, None, None, None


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
        characteristics=row.characteristics,
        how_to_apply=row.how_to_apply,
        warnings=row.warnings,
        medical=_product_medical(row),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _audit(authors: dict[UUID, AuthorLabel], user_id: UUID | None) -> tuple[str | None, str | None]:
    author = author_of(authors, user_id)
    if author is None:
        return None, None
    return author


def _to_summary(row: InventoryItem, authors: dict[UUID, AuthorLabel] | None = None) -> InventoryItemSummary:
    email, name = _audit(authors or {}, row.created_by_user_id)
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
        created_at=row.created_at,
        updated_at=row.updated_at,
        author_email=email,
        author_display_name=name,
    )


def _to_detail(row: InventoryItem, authors: dict[UUID, AuthorLabel] | None = None) -> InventoryItemDetail:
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
    email, name = _audit(authors or {}, row.created_by_user_id)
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
        created_at=row.created_at,
        updated_at=row.updated_at,
        author_email=email,
        author_display_name=name,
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
        q: str | None = None,
    ) -> PageResult[ReferenceProductSnapshot]:
        """function list_products."""
        limit = page.clamped_limit()
        statement = select(ReferenceProduct).where(ReferenceProduct.tenant_id == tenant_id)
        if not include_inactive:
            statement = statement.where(ReferenceProduct.is_active.is_(True))
        needle = (q or "").strip()
        if needle:
            pattern = f"%{needle}%"
            statement = statement.where(
                or_(
                    ReferenceProduct.code.ilike(pattern),
                    ReferenceProduct.name.ilike(pattern),
                )
            )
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

    def list_active_product_names(self, *, tenant_id: UUID) -> list[tuple[UUID, str]]:
        """Id and name of every active reference product, for near-duplicate checks."""
        rows = self._session.execute(
            select(ReferenceProduct.id, ReferenceProduct.name).where(
                ReferenceProduct.tenant_id == tenant_id,
                ReferenceProduct.is_active.is_(True),
            )
        )
        return [(row[0], row[1]) for row in rows]

    def find_active_product_by_exact_name(
        self,
        *,
        tenant_id: UUID,
        name: str,
    ) -> ReferenceProductSnapshot | None:
        """Active reference product with the same trimmed name (case-insensitive)."""
        normalized = name.strip()
        if not normalized:
            return None
        row = self._session.scalar(
            select(ReferenceProduct).where(
                ReferenceProduct.tenant_id == tenant_id,
                ReferenceProduct.is_active.is_(True),
                func.lower(func.btrim(ReferenceProduct.name)) == normalized.lower(),
            )
        )
        if row is None:
            return None
        return _to_product(row)

    def find_active_product_named_in(
        self,
        *,
        tenant_id: UUID,
        text: str,
    ) -> ReferenceProductSnapshot | None:
        """Longest active product name that appears inside ``text`` (case-insensitive)."""
        haystack = text.strip().lower()
        if not haystack:
            return None
        name = func.lower(func.btrim(ReferenceProduct.name))
        row = self._session.scalar(
            select(ReferenceProduct)
            .where(
                ReferenceProduct.tenant_id == tenant_id,
                ReferenceProduct.is_active.is_(True),
                func.length(name) >= 4,
                func.strpos(haystack, name) > 0,
            )
            .order_by(func.length(name).desc(), ReferenceProduct.id)
            .limit(1)
        )
        if row is None:
            return None
        return _to_product(row)

    def find_active_supplier_item_for_product(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        reference_product_id: UUID,
    ) -> InventoryItemDetail | None:
        """Active supplier SKU for one reference product, if any."""
        row = self._session.scalar(
            select(InventoryItem).where(
                InventoryItem.tenant_id == tenant_id,
                InventoryItem.supplier_id == supplier_id,
                InventoryItem.reference_product_id == reference_product_id,
                InventoryItem.is_active.is_(True),
                InventoryItem.deleted_at.is_(None),
            )
        )
        if row is None:
            return None
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[row.created_by_user_id])
        return _to_detail(row, authors)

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

        stage = _optional_text(request.stage_applicability)
        _assert_stage(self._session, tenant_id=tenant_id, stage=stage)

        (
            requires_vfd,
            withdrawal_days,
            storage_condition,
            controlled_schedule,
            active_ingredient,
        ) = _parse_medical_attrs(item_class=item_class, medical=request.medical)

        product = ReferenceProduct(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=request.code.strip(),
            name=_product_name(request.name),
            item_class=item_class,
            base_uom=request.base_uom.strip(),
            is_active=True,
            presentation=_optional_text(request.presentation),
            stage_applicability=stage,
            characteristics=_optional_text(request.characteristics),
            how_to_apply=_optional_text(request.how_to_apply),
            warnings=_optional_text(request.warnings),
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
            _raise_duplicate_reference_product(
                exc,
                code=request.code,
                name=request.name,
            )
        return _to_product(product)

    def update_product(  # pylint: disable=too-many-branches
        self,
        *,
        tenant_id: UUID,
        product_id: UUID,
        request: UpdateReferenceProductRequest,
    ) -> ReferenceProductSnapshot:
        """function update_product."""
        row = self._load_product(tenant_id=tenant_id, product_id=product_id)
        if row is None:
            raise ReferenceProductNotFoundError()

        if request.name is not None:
            row.name = _product_name(request.name)

        if request.clear_presentation:
            row.presentation = None
        elif request.presentation is not None:
            row.presentation = _optional_text(request.presentation)

        if request.clear_stage_applicability:
            row.stage_applicability = None
        elif request.stage_applicability is not None:
            stage = _optional_text(request.stage_applicability)
            _assert_stage(
                self._session,
                tenant_id=tenant_id,
                stage=stage,
                current=row.stage_applicability,
            )
            row.stage_applicability = stage

        if request.clear_characteristics:
            row.characteristics = None
        elif request.characteristics is not None:
            row.characteristics = _optional_text(request.characteristics)

        if request.clear_how_to_apply:
            row.how_to_apply = None
        elif request.how_to_apply is not None:
            row.how_to_apply = _optional_text(request.how_to_apply)

        if request.clear_warnings:
            row.warnings = None
        elif request.warnings is not None:
            row.warnings = _optional_text(request.warnings)

        if request.medical is not None:
            (
                requires_vfd,
                withdrawal_days,
                storage_condition,
                controlled_schedule,
                active_ingredient,
            ) = _parse_medical_attrs(item_class=row.item_class, medical=request.medical)
            row.requires_vfd = requires_vfd
            row.withdrawal_days = withdrawal_days
            row.storage_condition = storage_condition
            row.controlled_schedule = controlled_schedule
            row.active_ingredient = active_ingredient

        if request.is_active is not None:
            row.is_active = request.is_active

        try:
            self._session.flush()
        except IntegrityError as exc:
            _raise_duplicate_reference_product(
                exc,
                code=row.code,
                name=row.name,
            )
        return _to_product(row)

    def deactivate_product(self, *, tenant_id: UUID, product_id: UUID) -> ReferenceProductSnapshot:
        """function deactivate_product."""
        row = self._load_product(tenant_id=tenant_id, product_id=product_id)
        if row is None:
            raise ReferenceProductNotFoundError()
        row.is_active = False
        self._session.flush()
        return _to_product(row)

    def list_items(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
        q: str | None = None,
    ) -> PageResult[InventoryItemSummary]:
        """function list_items."""
        limit = page.clamped_limit()
        statement = select(InventoryItem).where(InventoryItem.tenant_id == tenant_id)
        if not include_inactive:
            statement = statement.where(InventoryItem.is_active.is_(True))
        needle = (q or "").strip()
        if needle:
            pattern = f"%{needle}%"
            statement = statement.where(
                or_(
                    InventoryItem.code.ilike(pattern),
                    InventoryItem.name.ilike(pattern),
                    InventoryItem.supplier_sku.ilike(pattern),
                )
            )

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
        authors = load_authors(
            self._session,
            tenant_id=tenant_id,
            user_ids=[row.created_by_user_id for row in page_rows],
        )
        items = tuple(_to_summary(row, authors) for row in page_rows)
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
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[row.created_by_user_id])
        return _to_detail(row, authors)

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
            item_code = secrets.token_hex(4)
        item_name = _product_name(request.name or "") or product.name
        item = InventoryItem(
            tenant_id=tenant_id,
            id=item_id,
            code=item_code,
            name=item_name,
            item_class=product.item_class,
            base_uom=product.base_uom,
            is_active=True,
            presentation=_optional_text(request.presentation) or product.presentation,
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
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[loaded.created_by_user_id])
        return _to_detail(loaded, authors)

    def deactivate_item(self, *, tenant_id: UUID, item_id: UUID) -> InventoryItemDetail:
        """function deactivate_item."""
        row = self._load(tenant_id=tenant_id, item_id=item_id)
        if row is None:
            raise InventoryItemNotFoundError()
        row.is_active = False
        if row.deleted_at is None:
            row.deleted_at = datetime.now(tz=UTC)
        self._session.flush()
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[row.created_by_user_id])
        return _to_detail(row, authors)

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
