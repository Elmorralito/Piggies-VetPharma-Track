"""SQLAlchemy: recent correction audits across ledger + metadata tables."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql.elements import ColumnElement

from piggies_vetpharma_track.application.ports.correction_audit_query import (
    KIND_LEDGER_MOVEMENT,
    KIND_PURCHASE_ORDER,
    KIND_PURCHASE_ORDER_LINE,
    KIND_STOCK_TRANSFER,
    CorrectionAuditHit,
    CorrectionAuditListQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineMetadataCorrection,
    PurchaseOrderMetadataCorrection,
)
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import (
    StockTransfer,
    StockTransferMetadataCorrection,
)


def _fields_changed(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, list):
        return tuple(str(item) for item in raw)
    if isinstance(raw, dict):
        return tuple(str(key) for key in raw)
    return ()


class SqlAlchemyCorrectionAuditQuery:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_recent(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        query: CorrectionAuditListQuery,
    ) -> tuple[CorrectionAuditHit, ...]:
        if query.site_ids is not None and not query.site_ids:
            return ()
        limit = max(1, min(query.limit, 100))
        # Over-fetch per source then merge so site filters do not starve one kind.
        per_source = limit
        hits: list[CorrectionAuditHit] = []
        hits.extend(self._ledger_movements(tenant_id=tenant_id, site_ids=query.site_ids, limit=per_source))
        hits.extend(self._purchase_orders(tenant_id=tenant_id, site_ids=query.site_ids, limit=per_source))
        hits.extend(self._purchase_order_lines(tenant_id=tenant_id, site_ids=query.site_ids, limit=per_source))
        hits.extend(self._stock_transfers(tenant_id=tenant_id, site_ids=query.site_ids, limit=per_source))
        hits.sort(key=lambda hit: hit.created_at, reverse=True)
        return tuple(hits[:limit])

    def _bin_on_site(self, *, tenant_id: UUID, site_ids: list[UUID], bin_col: Any) -> ColumnElement[bool]:
        b = aliased(Bin)
        p = aliased(Pen)
        br = aliased(Barn)
        return exists(
            select(1)
            .select_from(b)
            .join(p, and_(p.tenant_id == b.tenant_id, p.id == b.pen_id))
            .join(br, and_(br.tenant_id == p.tenant_id, br.id == p.barn_id))
            .where(
                b.tenant_id == tenant_id,
                b.id == bin_col,
                br.site_id.in_(site_ids),
            )
        )

    def _ledger_movements(
        self,
        *,
        tenant_id: UUID,
        site_ids: tuple[UUID, ...] | None,
        limit: int,
    ) -> list[CorrectionAuditHit]:
        stmt = (
            select(
                InputTransaction.id,
                InputTransaction.corrects_transaction_id,
                InputTransaction.movement_type,
                InputTransaction.quantity,
                InputTransaction.quantity_uom,
                InputTransaction.occurred_at,
                InventoryItem.code,
                InputTransaction.actor_user_id,
                AppUser.email,
                AppUser.display_name,
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == InputTransaction.tenant_id,
                    InventoryItem.id == InputTransaction.item_id,
                ),
            )
            .outerjoin(
                AppUser,
                and_(
                    AppUser.tenant_id == InputTransaction.tenant_id,
                    AppUser.id == InputTransaction.actor_user_id,
                ),
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.corrects_transaction_id.is_not(None),
                InputTransaction.source_count_line_id.is_(None),
            )
            .order_by(InputTransaction.occurred_at.desc())
            .limit(limit)
        )
        if site_ids is not None:
            stmt = stmt.where(
                self._bin_on_site(
                    tenant_id=tenant_id,
                    site_ids=list(site_ids),
                    bin_col=InputTransaction.bin_id,
                )
            )
        rows = self._session.execute(stmt).all()
        hits: list[CorrectionAuditHit] = []
        for row in rows:
            subject_id = row[1]
            if subject_id is None:
                continue
            qty = row[3]
            uom = row[4] or ""
            item_code = row[6] or ""
            hits.append(
                CorrectionAuditHit(
                    kind=KIND_LEDGER_MOVEMENT,
                    correction_id=row[0],
                    subject_id=subject_id,
                    subject_label=f"{row[2]} · {item_code} · {qty} {uom}".strip(),
                    reason=None,
                    fields_changed=("quantity",),
                    created_at=row[5],
                    actor_user_id=row[7],
                    actor_email=row[8],
                    actor_display_name=row[9],
                )
            )
        return hits

    def _purchase_orders(
        self,
        *,
        tenant_id: UUID,
        site_ids: tuple[UUID, ...] | None,
        limit: int,
    ) -> list[CorrectionAuditHit]:
        stmt = (
            select(
                PurchaseOrderMetadataCorrection.id,
                PurchaseOrderMetadataCorrection.purchase_order_id,
                PurchaseOrder.po_number,
                PurchaseOrderMetadataCorrection.reason,
                PurchaseOrderMetadataCorrection.fields_changed,
                PurchaseOrderMetadataCorrection.created_at,
                PurchaseOrderMetadataCorrection.created_by_user_id,
                AppUser.email,
                AppUser.display_name,
            )
            .join(
                PurchaseOrder,
                and_(
                    PurchaseOrder.tenant_id == PurchaseOrderMetadataCorrection.tenant_id,
                    PurchaseOrder.id == PurchaseOrderMetadataCorrection.purchase_order_id,
                ),
            )
            .outerjoin(
                AppUser,
                and_(
                    AppUser.tenant_id == PurchaseOrderMetadataCorrection.tenant_id,
                    AppUser.id == PurchaseOrderMetadataCorrection.created_by_user_id,
                ),
            )
            .where(PurchaseOrderMetadataCorrection.tenant_id == tenant_id)
            .order_by(PurchaseOrderMetadataCorrection.created_at.desc())
            .limit(limit)
        )
        if site_ids is not None:
            stmt = stmt.where(PurchaseOrder.destination_site_id.in_(list(site_ids)))
        rows = self._session.execute(stmt).all()
        return [
            CorrectionAuditHit(
                kind=KIND_PURCHASE_ORDER,
                correction_id=row[0],
                subject_id=row[1],
                subject_label=f"PO {row[2]}",
                reason=row[3],
                fields_changed=_fields_changed(row[4]),
                created_at=row[5],
                actor_user_id=row[6],
                actor_email=row[7],
                actor_display_name=row[8],
            )
            for row in rows
        ]

    def _purchase_order_lines(
        self,
        *,
        tenant_id: UUID,
        site_ids: tuple[UUID, ...] | None,
        limit: int,
    ) -> list[CorrectionAuditHit]:
        stmt = (
            select(
                PurchaseOrderLineMetadataCorrection.id,
                PurchaseOrderLineMetadataCorrection.purchase_order_line_id,
                PurchaseOrder.po_number,
                PurchaseOrderLine.line_number,
                PurchaseOrderLineMetadataCorrection.reason,
                PurchaseOrderLineMetadataCorrection.fields_changed,
                PurchaseOrderLineMetadataCorrection.created_at,
                PurchaseOrderLineMetadataCorrection.created_by_user_id,
                AppUser.email,
                AppUser.display_name,
            )
            .join(
                PurchaseOrderLine,
                and_(
                    PurchaseOrderLine.tenant_id == PurchaseOrderLineMetadataCorrection.tenant_id,
                    PurchaseOrderLine.id == PurchaseOrderLineMetadataCorrection.purchase_order_line_id,
                ),
            )
            .join(
                PurchaseOrder,
                and_(
                    PurchaseOrder.tenant_id == PurchaseOrderLine.tenant_id,
                    PurchaseOrder.id == PurchaseOrderLine.purchase_order_id,
                ),
            )
            .outerjoin(
                AppUser,
                and_(
                    AppUser.tenant_id == PurchaseOrderLineMetadataCorrection.tenant_id,
                    AppUser.id == PurchaseOrderLineMetadataCorrection.created_by_user_id,
                ),
            )
            .where(PurchaseOrderLineMetadataCorrection.tenant_id == tenant_id)
            .order_by(PurchaseOrderLineMetadataCorrection.created_at.desc())
            .limit(limit)
        )
        if site_ids is not None:
            stmt = stmt.where(PurchaseOrder.destination_site_id.in_(list(site_ids)))
        rows = self._session.execute(stmt).all()
        return [
            CorrectionAuditHit(
                kind=KIND_PURCHASE_ORDER_LINE,
                correction_id=row[0],
                subject_id=row[1],
                subject_label=f"PO {row[2]} · line {row[3]}",
                reason=row[4],
                fields_changed=_fields_changed(row[5]),
                created_at=row[6],
                actor_user_id=row[7],
                actor_email=row[8],
                actor_display_name=row[9],
            )
            for row in rows
        ]

    def _stock_transfers(
        self,
        *,
        tenant_id: UUID,
        site_ids: tuple[UUID, ...] | None,
        limit: int,
    ) -> list[CorrectionAuditHit]:
        stmt = (
            select(
                StockTransferMetadataCorrection.id,
                StockTransferMetadataCorrection.stock_transfer_id,
                StockTransfer.status,
                InventoryItem.code,
                StockTransferMetadataCorrection.reason,
                StockTransferMetadataCorrection.fields_changed,
                StockTransferMetadataCorrection.created_at,
                StockTransferMetadataCorrection.created_by_user_id,
                AppUser.email,
                AppUser.display_name,
            )
            .join(
                StockTransfer,
                and_(
                    StockTransfer.tenant_id == StockTransferMetadataCorrection.tenant_id,
                    StockTransfer.id == StockTransferMetadataCorrection.stock_transfer_id,
                ),
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == StockTransfer.tenant_id,
                    InventoryItem.id == StockTransfer.item_id,
                ),
            )
            .outerjoin(
                AppUser,
                and_(
                    AppUser.tenant_id == StockTransferMetadataCorrection.tenant_id,
                    AppUser.id == StockTransferMetadataCorrection.created_by_user_id,
                ),
            )
            .where(StockTransferMetadataCorrection.tenant_id == tenant_id)
            .order_by(StockTransferMetadataCorrection.created_at.desc())
            .limit(limit)
        )
        if site_ids is not None:
            sites = list(site_ids)
            stmt = stmt.where(
                or_(
                    self._bin_on_site(
                        tenant_id=tenant_id,
                        site_ids=sites,
                        bin_col=StockTransfer.source_bin_id,
                    ),
                    self._bin_on_site(
                        tenant_id=tenant_id,
                        site_ids=sites,
                        bin_col=StockTransfer.destination_bin_id,
                    ),
                )
            )
        rows = self._session.execute(stmt).all()
        return [
            CorrectionAuditHit(
                kind=KIND_STOCK_TRANSFER,
                correction_id=row[0],
                subject_id=row[1],
                subject_label=f"Transfer · {row[2]} · {row[3]}",
                reason=row[4],
                fields_changed=_fields_changed(row[5]),
                created_at=row[6],
                actor_user_id=row[7],
                actor_email=row[8],
                actor_display_name=row[9],
            )
            for row in rows
        ]
