"""SQLAlchemy adapter: reference products + inventory item catalog."""

# pylint: disable=too-many-lines

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, NoReturn
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.catalog_query import (
    CreateInventoryItemRequest,
    InventoryItemDetail,
    InventoryItemSummary,
    MedicalProductAttributes,
    UpdateInventoryItemRequest,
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
    CatalogInUseError,
    CatalogRepointInvalidError,
    DuplicateInventoryItemCodeError,
    DuplicateReferenceProductCodeError,
    DuplicateReferenceProductNameError,
    InvalidCatalogPriceError,
    InvalidFeedAttributesError,
    InvalidItemClassError,
    InvalidIvaPercentError,
    InvalidProductTagsError,
    InvalidStageApplicabilityError,
    InvalidStorageConditionError,
    InventoryItemNotFoundError,
    MedicalAttributesRequiredError,
    ReferenceProductNotFoundError,
)
from piggies_vetpharma_track.domain.catalog.tags import normalize_product_tags, normalize_tag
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
    ReferenceProductTag,
    UomConversion,
)
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import Vfd
from piggies_vetpharma_track.infrastructure.persistence.models.counts import InventoryCountLine
from piggies_vetpharma_track.infrastructure.persistence.models.custom_code import EntityCustomCode
from piggies_vetpharma_track.infrastructure.persistence.models.feed_mill import RationLine
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.models.platform import LotExpiryAlert
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from piggies_vetpharma_track.infrastructure.persistence.models.purchase_request import (
    PurchaseRequest,
    PurchaseRequestLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import StockPolicy
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer

_IMPACT_SAMPLE_LIMIT = 25


def _inventory_item_impact_label(
    *,
    code: str,
    name: str | None,
    presentation: str | None,
    supplier_sku: str | None,
    supplier_code: str | None,
    supplier_name: str | None,
) -> str:
    """Compact identity for repoint dialogs: item + supplier + pack cues."""
    trimmed_name = (name or "").strip()
    primary = f"{code} — {trimmed_name}" if trimmed_name else code
    parts = [primary]
    supplier_name = (supplier_name or "").strip()
    supplier_code = (supplier_code or "").strip()
    if supplier_name and supplier_code:
        parts.append(f"{supplier_name} ({supplier_code})")
    elif supplier_name:
        parts.append(supplier_name)
    elif supplier_code:
        parts.append(supplier_code)
    presentation = (presentation or "").strip()
    if presentation:
        parts.append(presentation)
    supplier_sku = (supplier_sku or "").strip()
    if supplier_sku:
        parts.append(f"SKU {supplier_sku}")
    return " · ".join(parts)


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


def _parse_feed_bulk_density(*, item_class: str, bulk_density: Decimal | None) -> Decimal | None:
    if bulk_density is None:
        return None
    if item_class != ITEM_CLASS_FEED_INGREDIENT:
        raise InvalidFeedAttributesError(
            message="bulk_density is only valid for feed_ingredient reference products",
            details={"item_class": item_class},
        )
    if bulk_density <= 0:
        raise InvalidFeedAttributesError(
            message="bulk_density must be positive",
            details={"bulk_density": str(bulk_density)},
        )
    return bulk_density


def _parse_item_price(*, unit_price: Decimal | None, currency: str | None) -> tuple[Decimal | None, str | None]:
    normalized_currency = _optional_text(currency)
    if normalized_currency is not None:
        normalized_currency = normalized_currency.upper()
    if (unit_price is None) != (normalized_currency is None):
        raise InvalidCatalogPriceError(
            details={
                "unit_price": str(unit_price) if unit_price is not None else None,
                "currency": normalized_currency,
            },
        )
    if unit_price is not None and unit_price < 0:
        raise InvalidCatalogPriceError(
            message="unit_price must be non-negative",
            details={"unit_price": str(unit_price)},
        )
    if normalized_currency is not None and (len(normalized_currency) != 3 or not normalized_currency.isalpha()):
        raise InvalidCatalogPriceError(
            message="currency must be a 3-letter ISO-4217 code",
            details={"currency": normalized_currency},
        )
    return unit_price, normalized_currency


def _parse_iva_percent(iva_percent: Decimal | None) -> Decimal | None:
    """Return the supplier's IVA percent for an item, or None when not printed.

    Raises:
        InvalidIvaPercentError: When the value is outside 0..100.
    """
    if iva_percent is not None and not Decimal("0") <= iva_percent <= Decimal("100"):
        raise InvalidIvaPercentError(details={"iva_percent": str(iva_percent)})
    return iva_percent


def _parse_feed_sack_weight(*, item_class: str, sack_weight: Decimal | None) -> Decimal | None:
    if sack_weight is None:
        return None
    if item_class != ITEM_CLASS_FEED_INGREDIENT:
        raise InvalidFeedAttributesError(
            message="sack_weight is only valid for feed_ingredient items",
            details={"item_class": item_class},
        )
    if sack_weight <= 0:
        raise InvalidFeedAttributesError(
            message="sack_weight must be positive",
            details={"sack_weight": str(sack_weight)},
        )
    return sack_weight


def _to_product(
    row: ReferenceProduct,
    *,
    tags: tuple[str, ...] = (),
) -> ReferenceProductSnapshot:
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
        bulk_density=row.bulk_density,
        medical=_product_medical(row),
        tags=tags,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _parse_exact_tag(tag: str | None) -> str | None:
    if tag is None or not tag.strip():
        return None
    try:
        exact_tag = normalize_tag(tag)
    except ValueError as exc:
        raise InvalidProductTagsError(str(exc)) from exc
    if exact_tag is None:
        raise InvalidProductTagsError("tag filter is empty")
    return exact_tag


def _tags_map(
    session: Session,
    *,
    tenant_id: UUID,
    product_ids: list[UUID],
) -> dict[UUID, tuple[str, ...]]:
    if not product_ids:
        return {}
    rows = session.execute(
        select(ReferenceProductTag.reference_product_id, ReferenceProductTag.tag)
        .where(
            ReferenceProductTag.tenant_id == tenant_id,
            ReferenceProductTag.reference_product_id.in_(product_ids),
        )
        .order_by(ReferenceProductTag.tag.asc())
    ).all()
    out: dict[UUID, list[str]] = {pid: [] for pid in product_ids}
    for product_id, tag in rows:
        out.setdefault(product_id, []).append(tag)
    return {pid: tuple(tags) for pid, tags in out.items()}


def _replace_product_tags(
    session: Session,
    *,
    tenant_id: UUID,
    product_id: UUID,
    tags: list[str],
) -> tuple[str, ...]:
    session.execute(
        delete(ReferenceProductTag).where(
            ReferenceProductTag.tenant_id == tenant_id,
            ReferenceProductTag.reference_product_id == product_id,
        )
    )
    for tag in tags:
        session.add(
            ReferenceProductTag(
                tenant_id=tenant_id,
                reference_product_id=product_id,
                tag=tag,
            )
        )
    session.flush()
    return tuple(tags)


def _audit(authors: dict[UUID, AuthorLabel], user_id: UUID | None) -> tuple[str | None, str | None]:
    author = author_of(authors, user_id)
    if author is None:
        return None, None
    return author


def _item_tags(
    session: Session,
    *,
    tenant_id: UUID,
    product_id: UUID | None,
) -> tuple[str, ...]:
    if product_id is None:
        return ()
    return _tags_map(session, tenant_id=tenant_id, product_ids=[product_id]).get(product_id, ())


def _to_summary(
    row: InventoryItem,
    authors: dict[UUID, AuthorLabel] | None = None,
    *,
    tags: tuple[str, ...] = (),
) -> InventoryItemSummary:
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
        iva_percent=row.iva_percent,
        reference_product_id=row.reference_product_id,
        sack_weight=row.feed_ingredient.sack_weight if row.feed_ingredient is not None else None,
        bulk_density=row.reference_product.bulk_density if row.reference_product is not None else None,
        tags=tags,
        created_at=row.created_at,
        updated_at=row.updated_at,
        author_email=email,
        author_display_name=name,
    )


def _to_detail(
    row: InventoryItem,
    authors: dict[UUID, AuthorLabel] | None = None,
    *,
    tags: tuple[str, ...] = (),
) -> InventoryItemDetail:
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
        sack_weight=row.feed_ingredient.sack_weight if row.feed_ingredient is not None else None,
        bulk_density=row.reference_product.bulk_density if row.reference_product is not None else None,
        presentation=row.presentation,
        stage_applicability=row.stage_applicability,
        supplier_sku=row.supplier_sku,
        supplier_id=row.supplier_id,
        unit_price=row.unit_price,
        currency=row.currency,
        iva_percent=row.iva_percent,
        reference_product_id=row.reference_product_id,
        tags=tags,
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
        tag: str | None = None,
    ) -> PageResult[ReferenceProductSnapshot]:
        """function list_products."""
        limit = page.clamped_limit()
        statement = select(ReferenceProduct).where(ReferenceProduct.tenant_id == tenant_id)
        if not include_inactive:
            statement = statement.where(ReferenceProduct.is_active.is_(True))
        exact_tag = _parse_exact_tag(tag)
        if exact_tag:
            statement = statement.where(
                select(ReferenceProductTag.tag)
                .where(
                    ReferenceProductTag.tenant_id == tenant_id,
                    ReferenceProductTag.reference_product_id == ReferenceProduct.id,
                    ReferenceProductTag.tag == exact_tag,
                )
                .exists()
            )
        needle = (q or "").strip()
        if needle:
            pattern = f"%{needle}%"
            tag_match = (
                select(ReferenceProductTag.tag)
                .where(
                    ReferenceProductTag.tenant_id == tenant_id,
                    ReferenceProductTag.reference_product_id == ReferenceProduct.id,
                    ReferenceProductTag.tag.ilike(pattern),
                )
                .exists()
            )
            statement = statement.where(
                or_(
                    ReferenceProduct.code.ilike(pattern),
                    ReferenceProduct.name.ilike(pattern),
                    tag_match,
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
        tags_by_id = _tags_map(
            self._session,
            tenant_id=tenant_id,
            product_ids=[row.id for row in page_rows],
        )
        items = tuple(_to_product(row, tags=tags_by_id.get(row.id, ())) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"code": last.code, "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)

    def list_tags(self, *, tenant_id: UUID, q: str | None = None) -> tuple[str, ...]:
        """Return distinct normalized tags owned by ``tenant_id`` sorted alphabetically."""
        statement = (
            select(ReferenceProductTag.tag)
            .where(ReferenceProductTag.tenant_id == tenant_id)
            .distinct()
            .order_by(ReferenceProductTag.tag.asc())
        )
        needle = (q or "").strip().lower()
        if needle:
            statement = statement.where(ReferenceProductTag.tag.ilike(f"%{needle}%"))
        rows = self._session.execute(statement).scalars().all()
        return tuple(rows)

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
        tags = _tags_map(self._session, tenant_id=tenant_id, product_ids=[product_id]).get(product_id, ())
        return _to_product(row, tags=tags)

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

        try:
            tags = normalize_product_tags(request.tags) or []
        except ValueError as exc:
            raise InvalidProductTagsError(str(exc)) from exc

        (
            requires_vfd,
            withdrawal_days,
            storage_condition,
            controlled_schedule,
            active_ingredient,
        ) = _parse_medical_attrs(item_class=item_class, medical=request.medical)
        bulk_density = _parse_feed_bulk_density(item_class=item_class, bulk_density=request.bulk_density)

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
            bulk_density=bulk_density,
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
        tag_tuple = _replace_product_tags(
            self._session,
            tenant_id=tenant_id,
            product_id=product.id,
            tags=tags,
        )
        return _to_product(product, tags=tag_tuple)

    def update_product(  # pylint: disable=too-many-branches,too-many-statements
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

        if request.clear_bulk_density:
            row.bulk_density = None
        elif request.bulk_density is not None:
            row.bulk_density = _parse_feed_bulk_density(
                item_class=row.item_class,
                bulk_density=request.bulk_density,
            )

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

        tags: tuple[str, ...] | None = None
        if request.tags is not None:
            try:
                normalized = normalize_product_tags(request.tags)
            except ValueError as exc:
                raise InvalidProductTagsError(str(exc)) from exc
            assert normalized is not None
            tags = _replace_product_tags(
                self._session,
                tenant_id=tenant_id,
                product_id=product_id,
                tags=normalized,
            )

        try:
            self._session.flush()
        except IntegrityError as exc:
            _raise_duplicate_reference_product(
                exc,
                code=row.code,
                name=row.name,
            )
        if tags is None:
            tags = _tags_map(self._session, tenant_id=tenant_id, product_ids=[product_id]).get(product_id, ())
        return _to_product(row, tags=tags)

    def deactivate_product(self, *, tenant_id: UUID, product_id: UUID) -> ReferenceProductSnapshot:
        """function deactivate_product."""
        row = self._load_product(tenant_id=tenant_id, product_id=product_id)
        if row is None:
            raise ReferenceProductNotFoundError()
        row.is_active = False
        self._session.flush()
        tags = _tags_map(self._session, tenant_id=tenant_id, product_ids=[product_id]).get(product_id, ())
        return _to_product(row, tags=tags)

    def delete_product(
        self,
        *,
        tenant_id: UUID,
        product_id: UUID,
        replacement_product_id: UUID | None = None,
    ) -> None:
        """Hard-delete a reference product; optionally repoint dependents first."""
        row = self._load_product(tenant_id=tenant_id, product_id=product_id)
        if row is None:
            raise ReferenceProductNotFoundError()
        impact = self._product_impact(tenant_id=tenant_id, product_id=product_id)
        if impact:
            if replacement_product_id is None:
                raise CatalogInUseError(
                    "Cannot delete this product while supplier items or purchase requests still use it",
                    details={
                        "blockers": list(impact.keys()),
                        "impact": impact,
                        "repoint_kind": "product",
                        "source_id": str(product_id),
                    },
                )
            self._repoint_product_dependents(
                tenant_id=tenant_id,
                product_id=product_id,
                replacement_product_id=replacement_product_id,
            )
        self._session.execute(
            delete(EntityCustomCode).where(
                EntityCustomCode.tenant_id == tenant_id,
                EntityCustomCode.entity_type == "reference_product",
                EntityCustomCode.entity_id == product_id,
            )
        )
        self._session.delete(row)
        self._session.flush()

    def _repoint_product_dependents(
        self,
        *,
        tenant_id: UUID,
        product_id: UUID,
        replacement_product_id: UUID,
    ) -> None:
        if replacement_product_id == product_id:
            raise CatalogRepointInvalidError(
                "Choose a different reference product as the replacement",
                details={"reason": "self"},
            )
        source = self._load_product(tenant_id=tenant_id, product_id=product_id)
        target = self._load_product(tenant_id=tenant_id, product_id=replacement_product_id)
        if source is None or target is None:
            raise CatalogRepointInvalidError(
                "Replacement reference product was not found",
                details={"reason": "not_found"},
            )
        # Cross-class is allowed: dependents only store the product FK; SKU item_class stays.
        self._session.execute(
            update(InventoryItem)
            .where(
                InventoryItem.tenant_id == tenant_id,
                InventoryItem.reference_product_id == product_id,
            )
            .values(reference_product_id=replacement_product_id)
        )
        self._session.execute(
            update(PurchaseRequestLine)
            .where(
                PurchaseRequestLine.tenant_id == tenant_id,
                PurchaseRequestLine.reference_product_id == product_id,
            )
            .values(reference_product_id=replacement_product_id)
        )
        self._session.flush()

    def _product_impact(self, *, tenant_id: UUID, product_id: UUID) -> dict[str, dict[str, object]]:
        impact: dict[str, dict[str, object]] = {}

        item_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(InventoryItem)
                .where(
                    InventoryItem.tenant_id == tenant_id,
                    InventoryItem.reference_product_id == product_id,
                )
            )
            or 0
        )
        if item_count > 0:
            rows = self._session.execute(
                select(
                    InventoryItem.id,
                    InventoryItem.code,
                    InventoryItem.name,
                    InventoryItem.presentation,
                    InventoryItem.supplier_sku,
                    Supplier.code.label("supplier_code"),
                    Supplier.name.label("supplier_name"),
                )
                .outerjoin(
                    Supplier,
                    and_(
                        Supplier.tenant_id == InventoryItem.tenant_id,
                        Supplier.id == InventoryItem.supplier_id,
                    ),
                )
                .where(
                    InventoryItem.tenant_id == tenant_id,
                    InventoryItem.reference_product_id == product_id,
                )
                .order_by(InventoryItem.code, InventoryItem.id)
                .limit(_IMPACT_SAMPLE_LIMIT)
            ).all()
            impact["inventory_items"] = {
                "count": item_count,
                "entries": [
                    {
                        "id": str(row.id),
                        "label": _inventory_item_impact_label(
                            code=row.code,
                            name=row.name,
                            presentation=row.presentation,
                            supplier_sku=row.supplier_sku,
                            supplier_code=row.supplier_code,
                            supplier_name=row.supplier_name,
                        ),
                    }
                    for row in rows
                ],
            }

        pr_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(PurchaseRequestLine)
                .where(
                    PurchaseRequestLine.tenant_id == tenant_id,
                    PurchaseRequestLine.reference_product_id == product_id,
                )
            )
            or 0
        )
        if pr_count > 0:
            pr_rows = self._session.execute(
                select(
                    PurchaseRequestLine.id.label("line_id"),
                    PurchaseRequestLine.line_number,
                    PurchaseRequest.id.label("request_id"),
                    PurchaseRequest.status,
                )
                .join(
                    PurchaseRequest,
                    and_(
                        PurchaseRequest.tenant_id == PurchaseRequestLine.tenant_id,
                        PurchaseRequest.id == PurchaseRequestLine.purchase_request_id,
                    ),
                )
                .where(
                    PurchaseRequestLine.tenant_id == tenant_id,
                    PurchaseRequestLine.reference_product_id == product_id,
                )
                .order_by(PurchaseRequest.id, PurchaseRequestLine.line_number)
                .limit(_IMPACT_SAMPLE_LIMIT)
            ).all()
            impact["purchase_request_lines"] = {
                "count": pr_count,
                "entries": [
                    {
                        "id": str(row.line_id),
                        "label": (f"PR {str(row.request_id)[:8]} · L{row.line_number} · {row.status}"),
                    }
                    for row in pr_rows
                ],
            }

        return impact

    def list_items(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
        q: str | None = None,
        tag: str | None = None,
    ) -> PageResult[InventoryItemSummary]:
        """function list_items."""
        limit = page.clamped_limit()
        statement = (
            select(InventoryItem)
            .where(InventoryItem.tenant_id == tenant_id)
            .options(
                selectinload(InventoryItem.feed_ingredient),
                selectinload(InventoryItem.reference_product),
            )
        )
        if not include_inactive:
            statement = statement.where(InventoryItem.is_active.is_(True))
        exact_tag = _parse_exact_tag(tag)
        if exact_tag:
            statement = statement.where(
                select(ReferenceProductTag.tag)
                .where(
                    ReferenceProductTag.tenant_id == tenant_id,
                    ReferenceProductTag.reference_product_id == InventoryItem.reference_product_id,
                    ReferenceProductTag.tag == exact_tag,
                )
                .exists()
            )
        needle = (q or "").strip()
        if needle:
            pattern = f"%{needle}%"
            tag_match = (
                select(ReferenceProductTag.tag)
                .where(
                    ReferenceProductTag.tenant_id == tenant_id,
                    ReferenceProductTag.reference_product_id == InventoryItem.reference_product_id,
                    ReferenceProductTag.tag.ilike(pattern),
                )
                .exists()
            )
            statement = statement.where(
                or_(
                    InventoryItem.code.ilike(pattern),
                    InventoryItem.name.ilike(pattern),
                    InventoryItem.supplier_sku.ilike(pattern),
                    tag_match,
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
        tags_by_product = _tags_map(
            self._session,
            tenant_id=tenant_id,
            product_ids=[row.reference_product_id for row in page_rows if row.reference_product_id is not None],
        )
        items = tuple(
            _to_summary(
                row,
                authors,
                tags=tags_by_product.get(row.reference_product_id, ()) if row.reference_product_id else (),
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
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[row.created_by_user_id])
        return _to_detail(
            row,
            authors,
            tags=_item_tags(self._session, tenant_id=tenant_id, product_id=row.reference_product_id),
        )

    def create_item(
        self,
        *,
        tenant_id: UUID,
        request: CreateInventoryItemRequest,
    ) -> InventoryItemDetail:
        """Create a stockable inventory item linked to an active reference product."""
        product = self._load_product(tenant_id=tenant_id, product_id=request.reference_product_id)
        if product is None or not product.is_active:
            raise ReferenceProductNotFoundError()

        unit_price, currency = _parse_item_price(unit_price=request.unit_price, currency=request.currency)
        sack_weight = _parse_feed_sack_weight(item_class=product.item_class, sack_weight=request.sack_weight)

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
        item_code = (request.code or "").strip() or secrets.token_hex(4)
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
            iva_percent=_parse_iva_percent(request.iva_percent),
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
                    sack_weight=sack_weight,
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
        return _to_detail(
            loaded,
            authors,
            tags=_item_tags(self._session, tenant_id=tenant_id, product_id=loaded.reference_product_id),
        )

    def update_item(  # pylint: disable=too-many-branches
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        request: UpdateInventoryItemRequest,
    ) -> InventoryItemDetail:
        """Update mutable fields on an inventory item, including feed sack_weight."""
        row = self._load(tenant_id=tenant_id, item_id=item_id)
        if row is None:
            raise InventoryItemNotFoundError()

        if request.name is not None:
            row.name = _product_name(request.name)
        if request.clear_presentation:
            row.presentation = None
        elif request.presentation is not None:
            row.presentation = _optional_text(request.presentation)
        if request.clear_supplier_sku:
            row.supplier_sku = None
        elif request.supplier_sku is not None:
            row.supplier_sku = _optional_text(request.supplier_sku)
        if request.clear_price:
            row.unit_price = None
            row.currency = None
        elif request.unit_price is not None or request.currency is not None:
            row.unit_price, row.currency = _parse_item_price(
                unit_price=request.unit_price,
                currency=request.currency,
            )
        if request.clear_iva_percent:
            row.iva_percent = None
        elif request.iva_percent is not None:
            row.iva_percent = _parse_iva_percent(request.iva_percent)
        if request.is_active is not None:
            row.is_active = request.is_active
            row.deleted_at = None if request.is_active else (row.deleted_at or datetime.now(tz=UTC))

        self._apply_item_sack_weight_patch(tenant_id=tenant_id, row=row, request=request)
        self._session.flush()
        loaded = self._load(tenant_id=tenant_id, item_id=item_id)
        assert loaded is not None
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[loaded.created_by_user_id])
        return _to_detail(
            loaded,
            authors,
            tags=_item_tags(self._session, tenant_id=tenant_id, product_id=loaded.reference_product_id),
        )

    def _apply_item_sack_weight_patch(
        self,
        *,
        tenant_id: UUID,
        row: InventoryItem,
        request: UpdateInventoryItemRequest,
    ) -> None:
        if not request.clear_sack_weight and request.sack_weight is None:
            return
        if row.item_class != ITEM_CLASS_FEED_INGREDIENT:
            raise InvalidFeedAttributesError(
                message="sack_weight is only valid for feed_ingredient items",
                details={"item_class": row.item_class},
            )
        new_weight = (
            None
            if request.clear_sack_weight
            else _parse_feed_sack_weight(item_class=row.item_class, sack_weight=request.sack_weight)
        )
        if row.feed_ingredient is None:
            self._session.add(
                FeedIngredient(
                    tenant_id=tenant_id,
                    id=row.id,
                    item_class=ITEM_CLASS_FEED_INGREDIENT,
                    sack_weight=new_weight,
                )
            )
            return
        row.feed_ingredient.sack_weight = new_weight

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

    def delete_item(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        replacement_item_id: UUID | None = None,
    ) -> None:
        """Hard-delete an item; optionally repoint dependents first."""
        row = self._load(tenant_id=tenant_id, item_id=item_id)
        if row is None:
            raise InventoryItemNotFoundError()
        impact = self._item_impact(tenant_id=tenant_id, item_id=item_id)
        if impact:
            if replacement_item_id is None:
                raise CatalogInUseError(
                    "Cannot delete this item while stock, orders, or other records still use it",
                    details={
                        "blockers": list(impact.keys()),
                        "impact": impact,
                        "repoint_kind": "item",
                        "source_id": str(item_id),
                    },
                )
            self._repoint_item_dependents(
                tenant_id=tenant_id,
                item_id=item_id,
                replacement_item_id=replacement_item_id,
            )
        self._session.execute(
            delete(MedicalProduct).where(
                MedicalProduct.tenant_id == tenant_id,
                MedicalProduct.id == item_id,
            )
        )
        self._session.execute(
            delete(FeedIngredient).where(
                FeedIngredient.tenant_id == tenant_id,
                FeedIngredient.id == item_id,
            )
        )
        self._session.execute(
            delete(UomConversion).where(
                UomConversion.tenant_id == tenant_id,
                UomConversion.item_id == item_id,
            )
        )
        self._session.execute(
            delete(EntityCustomCode).where(
                EntityCustomCode.tenant_id == tenant_id,
                EntityCustomCode.entity_type == "inventory_item",
                EntityCustomCode.entity_id == item_id,
            )
        )
        self._session.delete(row)
        self._session.flush()

    def _repoint_item_dependents(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        replacement_item_id: UUID,
    ) -> None:
        if replacement_item_id == item_id:
            raise CatalogRepointInvalidError(
                "Choose a different supplier item as the replacement",
                details={"reason": "self"},
            )
        source = self._load(tenant_id=tenant_id, item_id=item_id)
        target = self._load(tenant_id=tenant_id, item_id=replacement_item_id)
        if source is None or target is None:
            raise CatalogRepointInvalidError(
                "Replacement supplier item was not found",
                details={"reason": "not_found"},
            )
        if source.item_class != target.item_class:
            raise CatalogRepointInvalidError(
                "Replacement item must use the same item class",
                details={
                    "reason": "item_class_mismatch",
                    "source_item_class": source.item_class,
                    "target_item_class": target.item_class,
                },
            )
        if source.base_uom != target.base_uom:
            raise CatalogRepointInvalidError(
                "Replacement item must use the same base unit of measure",
                details={
                    "reason": "base_uom_mismatch",
                    "source_base_uom": source.base_uom,
                    "target_base_uom": target.base_uom,
                },
            )

        # Drop source rows that would collide on unique (tenant, item, …) keys.
        target_policy_bins = select(StockPolicy.bin_id).where(
            StockPolicy.tenant_id == tenant_id,
            StockPolicy.item_id == replacement_item_id,
        )
        self._session.execute(
            delete(StockPolicy).where(
                StockPolicy.tenant_id == tenant_id,
                StockPolicy.item_id == item_id,
                StockPolicy.bin_id.in_(target_policy_bins),
            )
        )
        target_ration_ids = select(RationLine.ration_id).where(
            RationLine.tenant_id == tenant_id,
            RationLine.item_id == replacement_item_id,
        )
        self._session.execute(
            delete(RationLine).where(
                RationLine.tenant_id == tenant_id,
                RationLine.item_id == item_id,
                RationLine.ration_id.in_(target_ration_ids),
            )
        )
        target_count_ids = select(InventoryCountLine.count_id).where(
            InventoryCountLine.tenant_id == tenant_id,
            InventoryCountLine.item_id == replacement_item_id,
        )
        self._session.execute(
            delete(InventoryCountLine).where(
                InventoryCountLine.tenant_id == tenant_id,
                InventoryCountLine.item_id == item_id,
                InventoryCountLine.count_id.in_(target_count_ids),
            )
        )

        # Avoid lot_code collisions under the replacement item.
        colliding_codes = {
            row[0]
            for row in self._session.execute(
                select(InventoryLot.lot_code).where(
                    InventoryLot.tenant_id == tenant_id,
                    InventoryLot.item_id == replacement_item_id,
                    InventoryLot.lot_code.in_(
                        select(InventoryLot.lot_code).where(
                            InventoryLot.tenant_id == tenant_id,
                            InventoryLot.item_id == item_id,
                        )
                    ),
                )
            ).all()
        }
        if colliding_codes:
            for lot in self._session.execute(
                select(InventoryLot).where(
                    InventoryLot.tenant_id == tenant_id,
                    InventoryLot.item_id == item_id,
                    InventoryLot.lot_code.in_(colliding_codes),
                )
            ).scalars():
                suffix = str(lot.id).replace("-", "")[:8]
                lot.lot_code = f"{lot.lot_code}~{suffix}"[:64]

        for model in (
            InventoryLot,
            InputTransaction,
            PurchaseOrderLine,
            PurchaseRequestLine,
            StockTransfer,
            InventoryCountLine,
            RationLine,
            StockPolicy,
            Vfd,
            LotExpiryAlert,
        ):
            self._session.execute(
                update(model)
                .where(model.tenant_id == tenant_id, model.item_id == item_id)
                .values(item_id=replacement_item_id)
            )
        self._session.flush()

    def _impact_bucket(
        self,
        *,
        count_stmt: Any,
        entry_rows: list[tuple[UUID, str]],
    ) -> dict[str, object] | None:
        count = int(self._session.scalar(count_stmt) or 0)
        if count <= 0:
            return None
        return {
            "count": count,
            "entries": [{"id": str(row_id), "label": label} for row_id, label in entry_rows],
        }

    def _item_impact(self, *, tenant_id: UUID, item_id: UUID) -> dict[str, dict[str, object]]:
        impact: dict[str, dict[str, object]] = {}

        lot_rows = self._session.execute(
            select(InventoryLot.id, InventoryLot.lot_code)
            .where(InventoryLot.tenant_id == tenant_id, InventoryLot.item_id == item_id)
            .order_by(InventoryLot.lot_code, InventoryLot.id)
            .limit(_IMPACT_SAMPLE_LIMIT)
        ).all()
        bucket = self._impact_bucket(
            count_stmt=select(func.count())
            .select_from(InventoryLot)
            .where(InventoryLot.tenant_id == tenant_id, InventoryLot.item_id == item_id),
            entry_rows=[(row.id, row.lot_code) for row in lot_rows],
        )
        if bucket:
            impact["lots"] = bucket

        ledger_rows = self._session.execute(
            select(
                InputTransaction.id,
                InputTransaction.movement_type,
                InputTransaction.quantity,
                InputTransaction.quantity_uom,
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.item_id == item_id,
            )
            .order_by(InputTransaction.occurred_at.desc(), InputTransaction.id)
            .limit(_IMPACT_SAMPLE_LIMIT)
        ).all()
        bucket = self._impact_bucket(
            count_stmt=select(func.count())
            .select_from(InputTransaction)
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.item_id == item_id,
            ),
            entry_rows=[
                (
                    row.id,
                    f"{row.movement_type} · {row.quantity} {row.quantity_uom}",
                )
                for row in ledger_rows
            ],
        )
        if bucket:
            impact["ledger"] = bucket

        po_rows = self._session.execute(
            select(
                PurchaseOrderLine.id.label("line_id"),
                PurchaseOrder.po_number,
                PurchaseOrderLine.line_number,
            )
            .join(
                PurchaseOrder,
                and_(
                    PurchaseOrder.tenant_id == PurchaseOrderLine.tenant_id,
                    PurchaseOrder.id == PurchaseOrderLine.purchase_order_id,
                ),
            )
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.item_id == item_id,
            )
            .order_by(PurchaseOrder.po_number, PurchaseOrderLine.line_number)
            .limit(_IMPACT_SAMPLE_LIMIT)
        ).all()
        bucket = self._impact_bucket(
            count_stmt=select(func.count())
            .select_from(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.item_id == item_id,
            ),
            entry_rows=[(row.line_id, f"PO {row.po_number} · L{row.line_number}") for row in po_rows],
        )
        if bucket:
            impact["purchase_order_lines"] = bucket

        pr_rows = self._session.execute(
            select(
                PurchaseRequestLine.id.label("line_id"),
                PurchaseRequest.id.label("request_id"),
                PurchaseRequestLine.line_number,
                PurchaseRequest.status,
            )
            .join(
                PurchaseRequest,
                and_(
                    PurchaseRequest.tenant_id == PurchaseRequestLine.tenant_id,
                    PurchaseRequest.id == PurchaseRequestLine.purchase_request_id,
                ),
            )
            .where(
                PurchaseRequestLine.tenant_id == tenant_id,
                PurchaseRequestLine.item_id == item_id,
            )
            .order_by(PurchaseRequest.id, PurchaseRequestLine.line_number)
            .limit(_IMPACT_SAMPLE_LIMIT)
        ).all()
        bucket = self._impact_bucket(
            count_stmt=select(func.count())
            .select_from(PurchaseRequestLine)
            .where(
                PurchaseRequestLine.tenant_id == tenant_id,
                PurchaseRequestLine.item_id == item_id,
            ),
            entry_rows=[
                (
                    row.line_id,
                    f"PR {str(row.request_id)[:8]} · L{row.line_number} · {row.status}",
                )
                for row in pr_rows
            ],
        )
        if bucket:
            impact["purchase_request_lines"] = bucket

        for key, model, id_col in (
            ("transfers", StockTransfer, StockTransfer.id),
            ("count_lines", InventoryCountLine, InventoryCountLine.id),
            ("ration_lines", RationLine, RationLine.id),
            ("stock_policies", StockPolicy, StockPolicy.id),
            ("expiry_alerts", LotExpiryAlert, LotExpiryAlert.id),
        ):
            id_rows = self._session.execute(
                select(id_col)
                .where(model.tenant_id == tenant_id, model.item_id == item_id)
                .order_by(id_col)
                .limit(_IMPACT_SAMPLE_LIMIT)
            ).all()
            bucket = self._impact_bucket(
                count_stmt=select(func.count())
                .select_from(model)
                .where(model.tenant_id == tenant_id, model.item_id == item_id),
                entry_rows=[(row[0], str(row[0])[:8]) for row in id_rows],
            )
            if bucket:
                impact[key] = bucket

        vfd_rows = self._session.execute(
            select(Vfd.id, Vfd.authorization_code, Vfd.version)
            .where(Vfd.tenant_id == tenant_id, Vfd.item_id == item_id)
            .order_by(Vfd.authorization_code, Vfd.version)
            .limit(_IMPACT_SAMPLE_LIMIT)
        ).all()
        bucket = self._impact_bucket(
            count_stmt=select(func.count()).select_from(Vfd).where(Vfd.tenant_id == tenant_id, Vfd.item_id == item_id),
            entry_rows=[(row.id, f"{row.authorization_code} v{row.version}") for row in vfd_rows],
        )
        if bucket:
            impact["vfds"] = bucket

        return impact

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
                selectinload(InventoryItem.reference_product),
            )
        ).scalar_one_or_none()


SqlAlchemyCatalogQuery = SqlAlchemyCatalogRepository
