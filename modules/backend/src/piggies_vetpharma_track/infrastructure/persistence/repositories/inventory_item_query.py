"""SQLAlchemy adapter: holistic inventory item search for stock typeahead."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy import String, and_, exists, false, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from piggies_vetpharma_track.application.ports.inventory_item_query import (
    InventoryItemSearchHit,
    InventoryItemSearchQuery,
)
from piggies_vetpharma_track.domain.catalog.search import (
    item_classes_for_token,
    parse_catalog_search_query,
)
from piggies_vetpharma_track.domain.ledger import derive_stock_on_hand
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    InventoryItem,
    MedicalProduct,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import Supplier
from piggies_vetpharma_track.infrastructure.persistence.repositories.search_filters import (
    apply_date_bounds,
)

# Accept ORM attributes or ColumnElements; callers pass InstrumentedAttribute[UUID].
BinFilter = Callable[[Any], ColumnElement[bool]]


def _bin_scope_filter(
    *,
    tenant_id: UUID,
    bin_id: UUID | None,
    site_ids: tuple[UUID, ...] | None,
) -> BinFilter | None:
    """Build a predicate restricting a ``bin_id`` column to the caller's scope."""
    if bin_id is not None:
        return lambda column: column == bin_id
    if site_ids is None:
        return None
    if not site_ids:
        return lambda _column: false()
    bins_in_scope = (
        select(Bin.id)
        .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
        .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
        .where(Bin.tenant_id == tenant_id, Barn.site_id.in_(list(site_ids)))
    )
    return lambda column: column.in_(bins_in_scope)


class SqlAlchemyInventoryItemQuery:
    """Join catalog, supplier, product, lots, and optional bin balances."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def search(  # pylint: disable=too-many-locals,too-many-branches
        self,
        *,
        tenant_id: UUID,
        query: InventoryItemSearchQuery,
    ) -> Sequence[InventoryItemSearchHit]:
        """function search."""
        limit = max(1, min(query.limit, 50))
        _classes_from_q, text_tokens, exact_id = parse_catalog_search_query(query.q)
        # Explicit structured classes are a hard filter; class words typed in
        # ``q`` are matched per token as "class OR text" below so "feed" still
        # finds an item named "Grower feed" that is classed as supply.
        item_classes = set(query.item_classes)

        # Bins that may contribute balances / lots: the working bin, else every
        # bin inside the caller's granted sites (``None`` = tenant-wide).
        bin_filter = _bin_scope_filter(tenant_id=tenant_id, bin_id=query.bin_id, site_ids=query.site_ids)

        # SQLAlchemy ``func.*`` returns are opaque to pylint.
        on_hand_qty = func.coalesce(func.sum(InputTransaction.quantity), 0)  # pylint: disable=assignment-from-no-return
        balance_stmt = (
            select(
                InputTransaction.item_id.label("item_id"),
                on_hand_qty.label("qty"),
                func.max(InputTransaction.quantity_uom).label("uom"),
            )
            .where(InputTransaction.tenant_id == tenant_id)
            .group_by(InputTransaction.item_id)
        )
        if bin_filter is not None:
            balance_stmt = balance_stmt.where(bin_filter(InputTransaction.bin_id))
        balance = balance_stmt.subquery()

        lot_filters = [
            InventoryLot.tenant_id == tenant_id,
            InventoryLot.item_id == InventoryItem.id,
        ]
        if bin_filter is not None:
            lot_filters.append(bin_filter(InventoryLot.bin_id))
        if text_tokens:
            lot_filters.append(or_(*[InventoryLot.lot_code.ilike(f"%{token}%") for token in text_tokens]))
        matched_lot = (
            select(InventoryLot.lot_code)
            .where(*lot_filters)
            .order_by(InventoryLot.lot_code.asc())
            .limit(1)
            .scalar_subquery()
        )

        stmt = (
            select(
                InventoryItem.id,
                InventoryItem.code,
                InventoryItem.name,
                InventoryItem.item_class,
                InventoryItem.base_uom,
                InventoryItem.supplier_sku,
                Supplier.code,
                Supplier.name,
                ReferenceProduct.code,
                ReferenceProduct.name,
                MedicalProduct.active_ingredient,
                balance.c.qty,
                balance.c.uom,
                matched_lot.label("matched_lot_code"),
                AppUser.email,
                AppUser.display_name,
                InventoryItem.created_at,
            )
            .join(
                ReferenceProduct,
                and_(
                    ReferenceProduct.tenant_id == InventoryItem.tenant_id,
                    ReferenceProduct.id == InventoryItem.reference_product_id,
                ),
            )
            .outerjoin(
                Supplier,
                and_(
                    Supplier.tenant_id == InventoryItem.tenant_id,
                    Supplier.id == InventoryItem.supplier_id,
                ),
            )
            .outerjoin(
                MedicalProduct,
                and_(
                    MedicalProduct.tenant_id == InventoryItem.tenant_id,
                    MedicalProduct.id == InventoryItem.id,
                ),
            )
            .outerjoin(
                AppUser,
                and_(
                    AppUser.tenant_id == InventoryItem.tenant_id,
                    AppUser.id == InventoryItem.created_by_user_id,
                ),
            )
            .outerjoin(balance, balance.c.item_id == InventoryItem.id)
            .where(InventoryItem.tenant_id == tenant_id)
        )

        include_deleted = query.deleted_presence is True or bool(query.deleted_bounds)
        if query.deleted_presence is False:
            stmt = stmt.where(InventoryItem.deleted_at.is_(None), InventoryItem.is_active.is_(True))
        elif include_deleted:
            if query.deleted_presence is True:
                stmt = stmt.where(or_(InventoryItem.deleted_at.is_not(None), InventoryItem.is_active.is_(False)))
        else:
            stmt = stmt.where(InventoryItem.is_active.is_(True))

        if exact_id is not None:
            stmt = stmt.where(InventoryItem.id == exact_id)
        if item_classes:
            stmt = stmt.where(InventoryItem.item_class.in_(sorted(item_classes)))
        if query.author_user_id is not None:
            stmt = stmt.where(InventoryItem.created_by_user_id == query.author_user_id)
        elif query.author_q:
            author_pattern = f"%{query.author_q}%"
            stmt = stmt.where(
                or_(
                    AppUser.email.ilike(author_pattern),
                    AppUser.display_name.ilike(author_pattern),
                )
            )
        stmt = apply_date_bounds(stmt, InventoryItem.created_at, query.created_bounds)
        stmt = apply_date_bounds(stmt, InventoryItem.deleted_at, query.deleted_bounds)

        for token in text_tokens:
            pattern = f"%{token}%"
            lot_exists = exists(
                select(InventoryLot.id).where(
                    InventoryLot.tenant_id == tenant_id,
                    InventoryLot.item_id == InventoryItem.id,
                    InventoryLot.lot_code.ilike(pattern),
                    *((bin_filter(InventoryLot.bin_id),) if bin_filter is not None else ()),
                )
            )
            token_classes = item_classes_for_token(token)
            class_match = (InventoryItem.item_class.in_(sorted(token_classes)),) if token_classes else ()
            stmt = stmt.where(
                or_(
                    *class_match,
                    InventoryItem.code.ilike(pattern),
                    InventoryItem.name.ilike(pattern),
                    InventoryItem.supplier_sku.ilike(pattern),
                    InventoryItem.item_class.ilike(pattern),
                    InventoryItem.id.cast(String).ilike(pattern),
                    ReferenceProduct.code.ilike(pattern),
                    ReferenceProduct.name.ilike(pattern),
                    ReferenceProduct.active_ingredient.ilike(pattern),
                    MedicalProduct.active_ingredient.ilike(pattern),
                    Supplier.code.ilike(pattern),
                    Supplier.name.ilike(pattern),
                    lot_exists,
                )
            )

        if query.bin_id is not None:
            stmt = stmt.order_by(
                balance.c.qty.desc().nulls_last(),
                InventoryItem.code.asc(),
                InventoryItem.id.asc(),
            )
        else:
            stmt = stmt.order_by(InventoryItem.code.asc(), InventoryItem.id.asc())

        stmt = stmt.limit(limit)
        # SQLAlchemy's Row typing caps at 10 columns; cast for the wide select.
        return tuple(
            InventoryItemSearchHit(
                item_id=row[0],
                item_code=str(row[1]),
                item_name=str(row[2]),
                item_class=str(row[3]),
                base_uom=str(row[4]),
                supplier_sku=str(row[5]) if row[5] is not None else None,
                supplier_code=str(row[6]) if row[6] is not None else None,
                supplier_name=str(row[7]) if row[7] is not None else None,
                product_code=str(row[8]) if row[8] is not None else None,
                product_name=str(row[9]) if row[9] is not None else None,
                active_ingredient=str(row[10]) if row[10] is not None else None,
                quantity_on_hand=(derive_stock_on_hand([Decimal(str(row[11]))]) if row[11] is not None else None),
                quantity_uom=str(row[12]) if row[12] is not None else None,
                matched_lot_code=str(row[13]) if row[13] is not None else None,
                actor_email=str(row[14]) if row[14] is not None else None,
                actor_display_name=str(row[15]) if row[15] is not None else None,
                created_at=row[16],
            )
            for row in (cast(Sequence[Any], raw) for raw in self._session.execute(stmt).all())
        )
