"""SQLAlchemy sources feeding the unified operational search.

Transactions and items delegate to their dedicated query adapters so the
corrections typeahead and the working-stock lookup share one engine. Purchase
orders and requests get purpose-built joins here.
"""

# pylint: disable=too-many-locals

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy import String, and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from piggies_vetpharma_track.application.ports.global_search import (
    GlobalSearchHit,
    GlobalSearchQuery,
)
from piggies_vetpharma_track.application.ports.inventory_item_query import (
    InventoryItemSearchQuery,
)
from piggies_vetpharma_track.application.ports.ledger_transaction_query import (
    LedgerTransactionSearchQuery,
)
from piggies_vetpharma_track.domain.search import (
    KIND_ITEM,
    KIND_PURCHASE_ORDER,
    KIND_PURCHASE_REQUEST,
    KIND_REPLENISHMENT_REQUEST,
    KIND_TRANSACTION,
    parse_uuid_token,
    split_search_tokens,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    InventoryItem,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from piggies_vetpharma_track.infrastructure.persistence.models.purchase_request import (
    PurchaseRequest,
    PurchaseRequestLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
    ReplenishmentRequest,
    StockPolicy,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_item_query import (
    SqlAlchemyInventoryItemQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_transaction_query import (
    SqlAlchemyLedgerTransactionQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.search_filters import (
    apply_date_bounds,
)

_STATUS_WORDS: frozenset[str] = frozenset(
    {"draft", "approved", "rejected", "dispatched", "pending", "converted", "cancelled"}
)


def _split_status_tokens(
    q: str,
    *,
    ignore: frozenset[str] = frozenset(),
) -> tuple[tuple[str, ...], tuple[str, ...], UUID | None]:
    """Return (statuses, text_tokens, exact_id) for request-style entities."""
    statuses: list[str] = []
    text: list[str] = []
    exact_id: UUID | None = None
    for token in split_search_tokens(q):
        parsed = parse_uuid_token(token)
        if parsed is not None:
            exact_id = parsed
            continue
        lower = token.lower()
        if lower in ignore:
            continue
        if lower in _STATUS_WORDS:
            statuses.append(lower)
            continue
        text.append(token)
    return tuple(statuses), tuple(text), exact_id


def _actor_label(email: str | None, name: str | None) -> str | None:
    if name:
        return str(name)
    if email:
        return str(email)
    return None


class LedgerTransactionSearchSource:
    """Adapt the ledger search adapter into typed global hits."""

    kind = KIND_TRANSACTION

    def __init__(self, session: Session) -> None:
        self._ledger = SqlAlchemyLedgerTransactionQuery(session)

    def search(self, *, tenant_id: UUID, query: GlobalSearchQuery) -> Sequence[GlobalSearchHit]:
        """function search."""
        # Ledger rows are immutable; deleted_* filters never match.
        if query.deleted_bounds or query.deleted_presence is True:
            return ()
        hits = self._ledger.search(
            tenant_id=tenant_id,
            query=LedgerTransactionSearchQuery(
                q=query.q,
                site_ids=query.site_ids,
                prefer_bin_id=query.bin_id,
                include_corrections=True,
                author_user_id=query.author_user_id,
                author_q=query.author_q,
                created_bounds=query.created_bounds,
                limit=query.limit,
            ),
        )
        results: list[GlobalSearchHit] = []
        for hit in hits:
            actor = _actor_label(hit.actor_email, hit.actor_display_name)
            lot = f" · lot {hit.lot_code}" if hit.lot_code else ""
            who = f" · {actor}" if actor else ""
            results.append(
                GlobalSearchHit(
                    kind=self.kind,
                    id=hit.transaction_id,
                    title=f"{hit.movement_type} · {hit.item_code} — {hit.item_name}",
                    subtitle=f"{hit.quantity} {hit.quantity_uom} · {hit.bin_code}{lot}{who}",
                    occurred_at=hit.occurred_at,
                    status=hit.movement_type,
                    item_id=hit.item_id,
                    bin_id=hit.bin_id,
                    quantity=hit.quantity,
                    quantity_uom=hit.quantity_uom,
                    actor_email=hit.actor_email,
                    actor_display_name=hit.actor_display_name,
                    flags=("already_corrected",) if hit.already_corrected else (),
                )
            )
        return tuple(results)


class InventoryItemSearchSource:
    """Adapt the catalog/stock item adapter into typed global hits."""

    kind = KIND_ITEM

    def __init__(self, session: Session) -> None:
        self._items = SqlAlchemyInventoryItemQuery(session)

    def search(self, *, tenant_id: UUID, query: GlobalSearchQuery) -> Sequence[GlobalSearchHit]:
        """function search."""
        if query.site_ids is not None and not query.site_ids:
            return ()
        hits = self._items.search(
            tenant_id=tenant_id,
            query=InventoryItemSearchQuery(
                q=query.q,
                bin_id=query.bin_id,
                site_ids=query.site_ids,
                author_user_id=query.author_user_id,
                author_q=query.author_q,
                created_bounds=query.created_bounds,
                deleted_bounds=query.deleted_bounds,
                deleted_presence=query.deleted_presence,
                limit=query.limit,
            ),
        )
        results: list[GlobalSearchHit] = []
        for hit in hits:
            parts = [hit.item_class]
            supplier = " ".join(p for p in (hit.supplier_code, hit.supplier_name) if p)
            if supplier:
                parts.append(supplier)
            if hit.active_ingredient:
                parts.append(hit.active_ingredient)
            if hit.matched_lot_code:
                parts.append(f"lot {hit.matched_lot_code}")
            if hit.quantity_on_hand is not None:
                parts.append(f"{hit.quantity_on_hand} {hit.quantity_uom or hit.base_uom}")
            actor = _actor_label(hit.actor_email, hit.actor_display_name)
            if actor:
                parts.append(actor)
            results.append(
                GlobalSearchHit(
                    kind=self.kind,
                    id=hit.item_id,
                    title=f"{hit.item_code} — {hit.item_name}",
                    subtitle=" · ".join(parts),
                    status=hit.item_class,
                    item_id=hit.item_id,
                    bin_id=query.bin_id,
                    quantity=hit.quantity_on_hand,
                    quantity_uom=hit.quantity_uom or hit.base_uom,
                    occurred_at=hit.created_at,
                    actor_email=hit.actor_email,
                    actor_display_name=hit.actor_display_name,
                )
            )
        return tuple(results)


class PurchaseOrderSearchSource:
    """Purchase orders by number, supplier, invoice ref, site, line item, or requester."""

    kind = KIND_PURCHASE_ORDER

    def __init__(self, session: Session) -> None:
        self._session = session

    def search(self, *, tenant_id: UUID, query: GlobalSearchQuery) -> Sequence[GlobalSearchHit]:  # pylint: disable=too-many-branches
        """function search."""
        if query.site_ids is not None and not query.site_ids:
            return ()
        # "po" is a kind hint shared with ledger receipts; it is not PO text.
        statuses, text_tokens, exact_id = _split_status_tokens(query.q, ignore=frozenset({"po"}))
        requester = aliased(AppUser)
        creator = aliased(AppUser)

        line_count = (
            select(func.count(PurchaseOrderLine.id))
            .where(
                PurchaseOrderLine.tenant_id == PurchaseOrder.tenant_id,
                PurchaseOrderLine.purchase_order_id == PurchaseOrder.id,
            )
            .scalar_subquery()
        )

        stmt = (
            select(
                PurchaseOrder.id,
                PurchaseOrder.po_number,
                PurchaseOrder.supplier_invoice_ref,
                PurchaseOrder.confirmed_at,
                PurchaseOrder.cancelled_at,
                PurchaseOrder.created_at,
                PurchaseOrder.destination_site_id,
                Supplier.code,
                Supplier.name,
                Site.code,
                func.coalesce(creator.email, requester.email),
                func.coalesce(creator.display_name, requester.display_name),
                line_count.label("line_count"),
            )
            .join(
                Supplier,
                and_(
                    Supplier.tenant_id == PurchaseOrder.tenant_id,
                    Supplier.id == PurchaseOrder.supplier_id,
                ),
            )
            .join(
                Site,
                and_(
                    Site.tenant_id == PurchaseOrder.tenant_id,
                    Site.id == PurchaseOrder.destination_site_id,
                ),
            )
            .outerjoin(
                PurchaseRequest,
                and_(
                    PurchaseRequest.tenant_id == PurchaseOrder.tenant_id,
                    PurchaseRequest.id == PurchaseOrder.purchase_request_id,
                ),
            )
            .outerjoin(
                requester,
                and_(
                    requester.tenant_id == PurchaseRequest.tenant_id,
                    requester.id == PurchaseRequest.requested_by_user_id,
                ),
            )
            .outerjoin(
                creator,
                and_(
                    creator.tenant_id == PurchaseOrder.tenant_id,
                    creator.id == PurchaseOrder.created_by_user_id,
                ),
            )
            .where(PurchaseOrder.tenant_id == tenant_id)
        )

        if query.site_ids is not None:
            stmt = stmt.where(PurchaseOrder.destination_site_id.in_(list(query.site_ids)))
        if exact_id is not None:
            stmt = stmt.where(or_(PurchaseOrder.id == exact_id, PurchaseOrder.purchase_request_id == exact_id))
        if "cancelled" in statuses:
            stmt = stmt.where(PurchaseOrder.cancelled_at.is_not(None))
        if query.author_user_id is not None:
            stmt = stmt.where(
                or_(
                    PurchaseOrder.created_by_user_id == query.author_user_id,
                    PurchaseRequest.requested_by_user_id == query.author_user_id,
                )
            )
        elif query.author_q:
            author_pattern = f"%{query.author_q}%"
            stmt = stmt.where(
                or_(
                    creator.email.ilike(author_pattern),
                    creator.display_name.ilike(author_pattern),
                    requester.email.ilike(author_pattern),
                    requester.display_name.ilike(author_pattern),
                )
            )
        stmt = apply_date_bounds(stmt, PurchaseOrder.created_at, query.created_bounds)
        if query.deleted_presence is True:
            stmt = stmt.where(PurchaseOrder.cancelled_at.is_not(None))
        elif query.deleted_presence is False:
            stmt = stmt.where(PurchaseOrder.cancelled_at.is_(None))
        stmt = apply_date_bounds(stmt, PurchaseOrder.cancelled_at, query.deleted_bounds)

        for token in text_tokens:
            pattern = f"%{token}%"
            line_item_match = (
                select(PurchaseOrderLine.id)
                .join(
                    InventoryItem,
                    and_(
                        InventoryItem.tenant_id == PurchaseOrderLine.tenant_id,
                        InventoryItem.id == PurchaseOrderLine.item_id,
                    ),
                )
                .where(
                    PurchaseOrderLine.tenant_id == PurchaseOrder.tenant_id,
                    PurchaseOrderLine.purchase_order_id == PurchaseOrder.id,
                    or_(InventoryItem.code.ilike(pattern), InventoryItem.name.ilike(pattern)),
                )
                .exists()
            )
            stmt = stmt.where(
                or_(
                    PurchaseOrder.po_number.ilike(pattern),
                    PurchaseOrder.supplier_invoice_ref.ilike(pattern),
                    PurchaseOrder.id.cast(String).ilike(pattern),
                    Supplier.code.ilike(pattern),
                    Supplier.name.ilike(pattern),
                    Site.code.ilike(pattern),
                    Site.name.ilike(pattern),
                    requester.email.ilike(pattern),
                    requester.display_name.ilike(pattern),
                    line_item_match,
                )
            )

        stmt = stmt.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc()).limit(
            max(1, min(query.limit, 50))
        )
        results: list[GlobalSearchHit] = []
        for raw in self._session.execute(stmt).all():
            row = cast(Sequence[Any], raw)
            if row[4] is not None:
                status = "cancelled"
            elif row[3] is not None:
                status = "confirmed"
            else:
                status = "draft"
            actor = _actor_label(row[10], row[11])
            invoice = f" · inv {row[2]}" if row[2] else ""
            who = f" · {actor}" if actor else ""
            results.append(
                GlobalSearchHit(
                    kind=self.kind,
                    id=row[0],
                    title=f"PO {row[1]} · {row[7]} {row[8]}",
                    subtitle=f"{status} · {row[9]} · {int(row[12])} line(s){invoice}{who}",
                    occurred_at=row[5],
                    status=status,
                    site_id=row[6],
                    actor_email=row[10],
                    actor_display_name=row[11],
                )
            )
        return tuple(results)


class PurchaseRequestSearchSource:
    """Worker purchase requests by requester, status, note, site, or line item."""

    kind = KIND_PURCHASE_REQUEST

    def __init__(self, session: Session) -> None:
        self._session = session

    def search(self, *, tenant_id: UUID, query: GlobalSearchQuery) -> Sequence[GlobalSearchHit]:
        """function search."""
        if query.site_ids is not None and not query.site_ids:
            return ()
        statuses, text_tokens, exact_id = _split_status_tokens(query.q)
        requester = aliased(AppUser)

        line_count = (
            select(func.count(PurchaseRequestLine.id))
            .where(
                PurchaseRequestLine.tenant_id == PurchaseRequest.tenant_id,
                PurchaseRequestLine.purchase_request_id == PurchaseRequest.id,
            )
            .scalar_subquery()
        )

        stmt = (
            select(
                PurchaseRequest.id,
                PurchaseRequest.status,
                PurchaseRequest.note,
                PurchaseRequest.created_at,
                PurchaseRequest.destination_site_id,
                Site.code,
                requester.email,
                requester.display_name,
                line_count.label("line_count"),
            )
            .join(
                Site,
                and_(
                    Site.tenant_id == PurchaseRequest.tenant_id,
                    Site.id == PurchaseRequest.destination_site_id,
                ),
            )
            .join(
                requester,
                and_(
                    requester.tenant_id == PurchaseRequest.tenant_id,
                    requester.id == PurchaseRequest.requested_by_user_id,
                ),
            )
            .where(PurchaseRequest.tenant_id == tenant_id)
        )

        if query.site_ids is not None:
            stmt = stmt.where(PurchaseRequest.destination_site_id.in_(list(query.site_ids)))
        if exact_id is not None:
            stmt = stmt.where(PurchaseRequest.id == exact_id)
        if statuses:
            stmt = stmt.where(PurchaseRequest.status.in_(sorted(set(statuses))))
        if query.author_user_id is not None:
            stmt = stmt.where(PurchaseRequest.requested_by_user_id == query.author_user_id)
        elif query.author_q:
            author_pattern = f"%{query.author_q}%"
            stmt = stmt.where(
                or_(
                    requester.email.ilike(author_pattern),
                    requester.display_name.ilike(author_pattern),
                )
            )
        stmt = apply_date_bounds(stmt, PurchaseRequest.created_at, query.created_bounds)
        if query.deleted_presence is True:
            stmt = stmt.where(PurchaseRequest.cancelled_at.is_not(None))
        elif query.deleted_presence is False:
            stmt = stmt.where(PurchaseRequest.cancelled_at.is_(None))
        stmt = apply_date_bounds(stmt, PurchaseRequest.cancelled_at, query.deleted_bounds)

        for token in text_tokens:
            pattern = f"%{token}%"
            line_item_match = (
                select(PurchaseRequestLine.id)
                .join(
                    ReferenceProduct,
                    and_(
                        ReferenceProduct.tenant_id == PurchaseRequestLine.tenant_id,
                        ReferenceProduct.id == PurchaseRequestLine.reference_product_id,
                    ),
                )
                .outerjoin(
                    InventoryItem,
                    and_(
                        InventoryItem.tenant_id == PurchaseRequestLine.tenant_id,
                        InventoryItem.id == PurchaseRequestLine.item_id,
                    ),
                )
                .where(
                    PurchaseRequestLine.tenant_id == PurchaseRequest.tenant_id,
                    PurchaseRequestLine.purchase_request_id == PurchaseRequest.id,
                    or_(
                        ReferenceProduct.code.ilike(pattern),
                        ReferenceProduct.name.ilike(pattern),
                        InventoryItem.code.ilike(pattern),
                        InventoryItem.name.ilike(pattern),
                    ),
                )
                .exists()
            )
            stmt = stmt.where(
                or_(
                    PurchaseRequest.note.ilike(pattern),
                    PurchaseRequest.status.ilike(pattern),
                    PurchaseRequest.id.cast(String).ilike(pattern),
                    Site.code.ilike(pattern),
                    Site.name.ilike(pattern),
                    requester.email.ilike(pattern),
                    requester.display_name.ilike(pattern),
                    line_item_match,
                )
            )

        stmt = stmt.order_by(PurchaseRequest.created_at.desc(), PurchaseRequest.id.desc()).limit(
            max(1, min(query.limit, 50))
        )
        results: list[GlobalSearchHit] = []
        for row in self._session.execute(stmt).all():
            actor = _actor_label(row[6], row[7]) or "unknown"
            note = f" · {row[2]}" if row[2] else ""
            results.append(
                GlobalSearchHit(
                    kind=self.kind,
                    id=row[0],
                    title=f"Request · {actor} · {row[5]}",
                    subtitle=f"{row[1]} · {int(row[8])} line(s){note}",
                    occurred_at=row[3],
                    status=str(row[1]),
                    site_id=row[4],
                    actor_email=row[6],
                    actor_display_name=row[7],
                )
            )
        return tuple(results)


class ReplenishmentRequestSearchSource:
    """System replenishment drafts by item, bin, status, or deciding user."""

    kind = KIND_REPLENISHMENT_REQUEST

    def __init__(self, session: Session) -> None:
        self._session = session

    def search(self, *, tenant_id: UUID, query: GlobalSearchQuery) -> Sequence[GlobalSearchHit]:
        """function search."""
        if query.site_ids is not None and not query.site_ids:
            return ()
        # System drafts are never soft-deleted.
        if query.deleted_bounds or query.deleted_presence is True:
            return ()
        statuses, text_tokens, exact_id = _split_status_tokens(query.q)
        decider = aliased(AppUser)

        stmt = (
            select(
                ReplenishmentRequest.id,
                ReplenishmentRequest.status,
                ReplenishmentRequest.suggested_qty,
                ReplenishmentRequest.quantity_uom,
                ReplenishmentRequest.created_at,
                StockPolicy.item_id,
                StockPolicy.bin_id,
                InventoryItem.code,
                InventoryItem.name,
                Bin.code,
                Barn.site_id,
                decider.email,
                decider.display_name,
            )
            .join(
                StockPolicy,
                and_(
                    StockPolicy.tenant_id == ReplenishmentRequest.tenant_id,
                    StockPolicy.id == ReplenishmentRequest.stock_policy_id,
                ),
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == StockPolicy.tenant_id,
                    InventoryItem.id == StockPolicy.item_id,
                ),
            )
            .join(Bin, and_(Bin.tenant_id == StockPolicy.tenant_id, Bin.id == StockPolicy.bin_id))
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .outerjoin(
                decider,
                and_(
                    decider.tenant_id == ReplenishmentRequest.tenant_id,
                    decider.id == ReplenishmentRequest.decided_by_user_id,
                ),
            )
            .where(ReplenishmentRequest.tenant_id == tenant_id)
        )

        if query.site_ids is not None:
            stmt = stmt.where(Barn.site_id.in_(list(query.site_ids)))
        if exact_id is not None:
            stmt = stmt.where(or_(ReplenishmentRequest.id == exact_id, StockPolicy.item_id == exact_id))
        if statuses:
            stmt = stmt.where(ReplenishmentRequest.status.in_(sorted(set(statuses))))
        if query.author_user_id is not None:
            stmt = stmt.where(ReplenishmentRequest.decided_by_user_id == query.author_user_id)
        elif query.author_q:
            author_pattern = f"%{query.author_q}%"
            stmt = stmt.where(
                or_(
                    decider.email.ilike(author_pattern),
                    decider.display_name.ilike(author_pattern),
                )
            )
        stmt = apply_date_bounds(stmt, ReplenishmentRequest.created_at, query.created_bounds)

        for token in text_tokens:
            pattern = f"%{token}%"
            stmt = stmt.where(
                or_(
                    ReplenishmentRequest.status.ilike(pattern),
                    ReplenishmentRequest.id.cast(String).ilike(pattern),
                    InventoryItem.code.ilike(pattern),
                    InventoryItem.name.ilike(pattern),
                    Bin.code.ilike(pattern),
                    Bin.name.ilike(pattern),
                    decider.email.ilike(pattern),
                    decider.display_name.ilike(pattern),
                )
            )

        if query.bin_id is not None:
            # Working-bin rows first; other bins still surface (bias, not filter).
            stmt = stmt.order_by(
                (StockPolicy.bin_id == query.bin_id).desc(),
                ReplenishmentRequest.created_at.desc(),
                ReplenishmentRequest.id.desc(),
            )
        else:
            stmt = stmt.order_by(
                ReplenishmentRequest.created_at.desc(),
                ReplenishmentRequest.id.desc(),
            )
        stmt = stmt.limit(max(1, min(query.limit, 50)))
        results: list[GlobalSearchHit] = []
        for raw in self._session.execute(stmt).all():
            row = cast(Sequence[Any], raw)
            actor = _actor_label(row[11], row[12])
            who = f" · {actor}" if actor else ""
            results.append(
                GlobalSearchHit(
                    kind=self.kind,
                    id=row[0],
                    title=f"Replenish · {row[7]} — {row[8]}",
                    subtitle=f"{row[1]} · {Decimal(str(row[2]))} {row[3]} · {row[9]}{who}",
                    occurred_at=row[4],
                    status=str(row[1]),
                    site_id=row[10],
                    item_id=row[5],
                    bin_id=row[6],
                    quantity=Decimal(str(row[2])),
                    quantity_uom=str(row[3]),
                    actor_email=row[11],
                    actor_display_name=row[12],
                )
            )
        return tuple(results)
