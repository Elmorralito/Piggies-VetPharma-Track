"""SQLAlchemy adapter: search ledger rows for correction picking."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy import String, and_, exists, or_, select
from sqlalchemy.orm import Session, aliased

from piggies_vetpharma_track.application.ports.ledger_transaction_query import (
    LedgerTransactionHit,
    LedgerTransactionSearchQuery,
)
from piggies_vetpharma_track.domain.ledger.search import parse_ledger_search_query
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.repositories.search_filters import (
    apply_date_bounds,
)


class SqlAlchemyLedgerTransactionQuery:
    """Join ledger facts with item/actor/lot for free-text search."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def search(
        self,
        *,
        tenant_id: UUID,
        query: LedgerTransactionSearchQuery,
    ) -> Sequence[LedgerTransactionHit]:
        """function search."""
        limit = max(1, min(query.limit, 50))
        movement_from_q, text_tokens, exact_id = parse_ledger_search_query(query.q)
        movement_types = set(query.movement_types) | set(movement_from_q)

        correction = aliased(InputTransaction)
        already_corrected = exists(
            select(correction.id).where(
                correction.tenant_id == tenant_id,
                correction.corrects_transaction_id == InputTransaction.id,
                correction.source_count_line_id.is_(None),
            )
        )

        stmt = (
            select(
                InputTransaction.id,
                InputTransaction.movement_type,
                InputTransaction.quantity,
                InputTransaction.quantity_uom,
                InputTransaction.occurred_at,
                InputTransaction.item_id,
                InventoryItem.code,
                InventoryItem.name,
                InputTransaction.bin_id,
                Bin.code,
                InputTransaction.lot_id,
                InventoryLot.lot_code,
                InputTransaction.actor_user_id,
                AppUser.email,
                AppUser.display_name,
                already_corrected.label("already_corrected"),
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == InputTransaction.tenant_id,
                    InventoryItem.id == InputTransaction.item_id,
                ),
            )
            .join(
                Bin,
                and_(
                    Bin.tenant_id == InputTransaction.tenant_id,
                    Bin.id == InputTransaction.bin_id,
                ),
            )
            .outerjoin(
                InventoryLot,
                and_(
                    InventoryLot.tenant_id == InputTransaction.tenant_id,
                    InventoryLot.id == InputTransaction.lot_id,
                ),
            )
            .outerjoin(
                AppUser,
                and_(
                    AppUser.tenant_id == InputTransaction.tenant_id,
                    AppUser.id == InputTransaction.actor_user_id,
                ),
            )
            .where(InputTransaction.tenant_id == tenant_id)
        )

        if not query.include_corrections:
            # Correction rows themselves are not valid correction originals.
            stmt = stmt.where(InputTransaction.corrects_transaction_id.is_(None))

        if query.site_ids is not None:
            if not query.site_ids:
                return ()
            stmt = (
                stmt.join(
                    Pen,
                    and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id),
                )
                .join(
                    Barn,
                    and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id),
                )
                .where(Barn.site_id.in_(list(query.site_ids)))
            )

        if exact_id is not None:
            stmt = stmt.where(InputTransaction.id == exact_id)
        if movement_types:
            stmt = stmt.where(InputTransaction.movement_type.in_(sorted(movement_types)))
        if query.author_user_id is not None:
            stmt = stmt.where(InputTransaction.actor_user_id == query.author_user_id)
        elif query.author_q:
            author_pattern = f"%{query.author_q}%"
            stmt = stmt.where(
                or_(
                    AppUser.email.ilike(author_pattern),
                    AppUser.display_name.ilike(author_pattern),
                )
            )
        stmt = apply_date_bounds(stmt, InputTransaction.created_at, query.created_bounds)

        for token in text_tokens:
            pattern = f"%{token}%"
            stmt = stmt.where(
                or_(
                    InventoryItem.code.ilike(pattern),
                    InventoryItem.name.ilike(pattern),
                    Bin.code.ilike(pattern),
                    Bin.name.ilike(pattern),
                    InventoryLot.lot_code.ilike(pattern),
                    AppUser.email.ilike(pattern),
                    AppUser.display_name.ilike(pattern),
                    InputTransaction.movement_type.ilike(pattern),
                    InputTransaction.id.cast(String).ilike(pattern),
                )
            )

        if query.prefer_bin_id is not None:
            stmt = stmt.order_by(
                (InputTransaction.bin_id == query.prefer_bin_id).desc(),
                InputTransaction.occurred_at.desc(),
                InputTransaction.id.desc(),
            )
        else:
            stmt = stmt.order_by(InputTransaction.occurred_at.desc(), InputTransaction.id.desc())
        stmt = stmt.limit(limit)
        # SQLAlchemy's Row typing caps at 10 columns; cast for the wide select.
        return tuple(
            LedgerTransactionHit(
                transaction_id=row[0],
                movement_type=str(row[1]),
                quantity=Decimal(str(row[2])),
                quantity_uom=str(row[3]),
                occurred_at=row[4],
                item_id=row[5],
                item_code=str(row[6]),
                item_name=str(row[7]),
                bin_id=row[8],
                bin_code=str(row[9]),
                lot_id=row[10],
                lot_code=str(row[11]) if row[11] is not None else None,
                actor_user_id=row[12],
                actor_email=str(row[13]) if row[13] is not None else None,
                actor_display_name=str(row[14]) if row[14] is not None else None,
                already_corrected=bool(row[15]),
            )
            for row in (cast(Sequence[Any], raw) for raw in self._session.execute(stmt).all())
        )
