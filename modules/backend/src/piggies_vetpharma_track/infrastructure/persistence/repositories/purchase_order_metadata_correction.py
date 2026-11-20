"""SQLAlchemy: PO metadata search + audited header corrections."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import String, and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.purchase_order_metadata_correction import (
    CorrectPurchaseOrderMetadataRequest,
    CorrectPurchaseOrderMetadataResult,
    PurchaseOrderCorrectionSearchHit,
    PurchaseOrderCorrectionSearchQuery,
    RestorePurchaseOrderRequest,
    SoftDeletePurchaseOrderRequest,
)
from piggies_vetpharma_track.domain.procurement.errors import (
    PurchaseOrderAlreadyCancelledError,
    PurchaseOrderCancelConflictError,
    PurchaseOrderMetadataNoopError,
    PurchaseOrderMetadataReasonRequiredError,
    PurchaseOrderNotCancelledError,
    PurchaseOrderNotFoundError,
    PurchaseOrderSupplierChangeBlockedError,
    SupplierNotFoundError,
)
from piggies_vetpharma_track.domain.procurement.purchase_order import (
    PurchaseOrderLineReceiptView,
    derive_po_header_status,
)
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderMetadataCorrection,
    Supplier,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptDocumentBundle,
    ReceiptImport,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.procurement import _line_qty_received

_SHA_PO = re.compile(r"^[a-f0-9]{64}$", re.IGNORECASE)


def _location_label(code: str, name: str) -> str:
    return f"{name} ({code})" if code else name


def _receipt_backed(po_number: str) -> bool:
    return bool(_SHA_PO.match(po_number.strip()))


class SqlAlchemyPurchaseOrderMetadataCorrectionQuery:
    def __init__(self, session: Session) -> None:
        self._session = session

    def search(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        query: PurchaseOrderCorrectionSearchQuery,
    ) -> tuple[PurchaseOrderCorrectionSearchHit, ...]:
        q = query.q.strip()
        if not q:
            return ()
        limit = max(1, min(query.limit, 50))
        stmt = (
            select(
                PurchaseOrder.id,
                PurchaseOrder.po_number,
                PurchaseOrder.confirmed_at,
                PurchaseOrder.cancelled_at,
                PurchaseOrder.destination_site_id,
                Site.code,
                Site.name,
                PurchaseOrder.supplier_id,
                Supplier.code,
                Supplier.name,
                PurchaseOrder.supplier_invoice_ref,
                PurchaseOrder.invoice_date,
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
            .where(PurchaseOrder.tenant_id == tenant_id)
        )
        if query.site_ids is not None:
            if not query.site_ids:
                return ()
            stmt = stmt.where(PurchaseOrder.destination_site_id.in_(query.site_ids))

        exact_uuid: UUID | None = None
        try:
            exact_uuid = UUID(q)
        except ValueError:
            exact_uuid = None

        if exact_uuid is not None:
            stmt = stmt.where(PurchaseOrder.id == exact_uuid)
        elif _SHA_PO.match(q):
            stmt = stmt.where(func.lower(PurchaseOrder.po_number) == q.lower())
        else:
            pattern = f"%{q}%"
            stmt = stmt.where(
                or_(
                    PurchaseOrder.po_number.ilike(pattern),
                    PurchaseOrder.supplier_invoice_ref.ilike(pattern),
                    Supplier.code.ilike(pattern),
                    Supplier.name.ilike(pattern),
                    Site.code.ilike(pattern),
                    Site.name.ilike(pattern),
                    PurchaseOrder.id.cast(String).ilike(pattern),
                )
            )

        stmt = stmt.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc()).limit(limit)
        rows = self._session.execute(stmt).all()
        if not rows:
            return ()

        po_ids = [row[0] for row in rows]
        po_by_id: dict[UUID, PurchaseOrder] = {
            po.id: po
            for po in self._session.scalars(
                select(PurchaseOrder)
                .where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.id.in_(po_ids))
                .options(selectinload(PurchaseOrder.lines))
            ).all()
        }
        hits: list[PurchaseOrderCorrectionSearchHit] = []
        for row in rows:
            po = po_by_id.get(row[0])
            if po is None:
                continue
            line_views = tuple(
                PurchaseOrderLineReceiptView(
                    qty_ordered=line.qty_ordered,
                    qty_received=_line_qty_received(line),
                    cancelled_at=line.cancelled_at,
                )
                for line in po.lines
            )
            status = derive_po_header_status(
                confirmed_at=po.confirmed_at,
                lines=line_views,
                cancelled_at=po.cancelled_at,
            )
            site_label = _location_label(row[5], row[6])
            supplier_label = _location_label(row[8], row[9])
            hits.append(
                PurchaseOrderCorrectionSearchHit(
                    purchase_order_id=po.id,
                    po_number=row[1],
                    status=status,
                    destination_site_id=row[4],
                    destination_site_label=site_label,
                    supplier_id=row[7],
                    supplier_label=supplier_label,
                    supplier_invoice_ref=row[10],
                    invoice_date=row[11],
                    receipt_backed=_receipt_backed(row[1]),
                    cancelled_at=po.cancelled_at,
                )
            )
        return tuple(hits)


class SqlAlchemyPurchaseOrderMetadataCorrector:
    def __init__(self, session: Session) -> None:
        self._session = session

    def correct(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: CorrectPurchaseOrderMetadataRequest,
    ) -> CorrectPurchaseOrderMetadataResult:
        reason = request.reason.strip()
        if len(reason) < 3:
            raise PurchaseOrderMetadataReasonRequiredError()
        if not request.fields:
            raise PurchaseOrderMetadataNoopError()

        po = self._session.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.id == request.purchase_order_id)
            .options(selectinload(PurchaseOrder.lines))
        ).scalar_one_or_none()
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.cancelled_at is not None:
            raise PurchaseOrderAlreadyCancelledError()

        has_received = any(_line_qty_received(line) > 0 for line in po.lines)

        before: dict[str, str | None] = {
            "destination_site_id": str(po.destination_site_id),
            "supplier_id": str(po.supplier_id),
            "invoice_date": po.invoice_date.isoformat() if po.invoice_date else None,
            "supplier_invoice_ref": po.supplier_invoice_ref,
        }
        changed: list[str] = []

        if (
            "destination_site_id" in request.fields
            and request.destination_site_id is not None
            and request.destination_site_id != po.destination_site_id
        ):
            site = self._session.scalar(
                select(Site.id).where(
                    Site.tenant_id == tenant_id,
                    Site.id == request.destination_site_id,
                    Site.is_active.is_(True),
                    Site.deleted_at.is_(None),
                )
            )
            if site is None:
                raise PurchaseOrderNotFoundError()
            po.destination_site_id = request.destination_site_id
            changed.append("destination_site_id")

        if "supplier_id" in request.fields and request.supplier_id is not None:
            if has_received and request.supplier_id != po.supplier_id:
                raise PurchaseOrderSupplierChangeBlockedError()
            if request.supplier_id != po.supplier_id:
                supplier = self._session.scalar(
                    select(Supplier.id).where(
                        Supplier.tenant_id == tenant_id,
                        Supplier.id == request.supplier_id,
                        Supplier.is_active.is_(True),
                        Supplier.deleted_at.is_(None),
                    )
                )
                if supplier is None:
                    raise SupplierNotFoundError()
                po.supplier_id = request.supplier_id
                changed.append("supplier_id")

        if "invoice_date" in request.fields:
            new_date = request.invoice_date
            old_iso = po.invoice_date.isoformat() if po.invoice_date else None
            new_iso = new_date.isoformat() if new_date else None
            if old_iso != new_iso:
                po.invoice_date = new_date
                changed.append("invoice_date")

        if "supplier_invoice_ref" in request.fields:
            ref = (request.supplier_invoice_ref or "").strip() or None
            if ref != po.supplier_invoice_ref:
                po.supplier_invoice_ref = ref
                changed.append("supplier_invoice_ref")

        if not changed:
            raise PurchaseOrderMetadataNoopError()

        after: dict[str, str | None] = {
            "destination_site_id": str(po.destination_site_id),
            "supplier_id": str(po.supplier_id),
            "invoice_date": po.invoice_date.isoformat() if po.invoice_date else None,
            "supplier_invoice_ref": po.supplier_invoice_ref,
        }
        if has_received and "destination_site_id" in changed:
            after["audit_note"] = "destination_site_changed_with_receipts_stock_unchanged"
        receipt_sync = self._sync_linked_receipt_import(
            tenant_id=tenant_id,
            po=po,
            fields_changed=changed,
        )
        if receipt_sync:
            after.update(receipt_sync)
            if receipt_sync.get("receipt_fields_synced"):
                changed.append("receipt_import_synced")
        row = PurchaseOrderMetadataCorrection(
            tenant_id=tenant_id,
            purchase_order_id=po.id,
            reason=reason,
            fields_changed=changed,
            before_values=before,
            after_values=after,
            created_by_user_id=actor_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return CorrectPurchaseOrderMetadataResult(
            correction_id=row.id,
            purchase_order_id=po.id,
            fields_changed=tuple(changed),
        )

    def soft_delete(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: SoftDeletePurchaseOrderRequest,
    ) -> CorrectPurchaseOrderMetadataResult:
        """Soft-delete (cancel) a PO with no receipts; audit ``cancelled_at``."""
        reason = request.reason.strip()
        if len(reason) < 3:
            raise PurchaseOrderMetadataReasonRequiredError()
        po = self._session.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.id == request.purchase_order_id)
            .options(selectinload(PurchaseOrder.lines))
        ).scalar_one_or_none()
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.cancelled_at is not None:
            raise PurchaseOrderAlreadyCancelledError()
        for line in po.lines:
            if _line_qty_received(line) > 0:
                raise PurchaseOrderCancelConflictError(
                    details={"purchase_order_id": str(po.id)},
                )
        when = datetime.now(UTC)
        before: dict[str, object] = {
            "cancelled_at": None,
            "line_ids_cancelled": [],
        }
        line_ids: list[str] = []
        po.cancelled_at = when
        # Stamp every zero-receipt line to the soft-delete time — including lines
        # cancelled earlier — so restore can clear the whole operable set.
        for line in po.lines:
            if _line_qty_received(line) > 0:
                continue
            if line.cancelled_at != when:
                line.cancelled_at = when
                line_ids.append(str(line.id))
        after = {
            "cancelled_at": when.isoformat(),
            "line_ids_cancelled": line_ids,
        }
        changed = ["cancelled_at"]
        if line_ids:
            changed.append("lines_cancelled")
        row = PurchaseOrderMetadataCorrection(
            tenant_id=tenant_id,
            purchase_order_id=po.id,
            reason=reason,
            fields_changed=changed,
            before_values=before,
            after_values=after,
            created_by_user_id=actor_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return CorrectPurchaseOrderMetadataResult(
            correction_id=row.id,
            purchase_order_id=po.id,
            fields_changed=tuple(changed),
        )

    def restore(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: RestorePurchaseOrderRequest,
    ) -> CorrectPurchaseOrderMetadataResult:
        """Restore a soft-deleted PO; clear header cancel and all zero-receipt line cancels."""
        reason = request.reason.strip()
        if len(reason) < 3:
            raise PurchaseOrderMetadataReasonRequiredError()
        po = self._session.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.id == request.purchase_order_id)
            .options(selectinload(PurchaseOrder.lines))
        ).scalar_one_or_none()
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.cancelled_at is None:
            raise PurchaseOrderNotCancelledError(details={"purchase_order_id": str(po.id)})
        header_cancel = po.cancelled_at
        before = {
            "cancelled_at": header_cancel.isoformat(),
            "line_ids_restored": [],
        }
        line_ids: list[str] = []
        # Soft-delete forbids received qty; clear every cancelled zero-receipt line so
        # pre-cancelled lines (different timestamps) cannot leave a broken open header.
        for line in po.lines:
            if line.cancelled_at is not None and _line_qty_received(line) == 0:
                line.cancelled_at = None
                line_ids.append(str(line.id))
        po.cancelled_at = None
        after = {
            "cancelled_at": None,
            "line_ids_restored": line_ids,
        }
        changed = ["cancelled_at"]
        if line_ids:
            changed.append("lines_restored")
        row = PurchaseOrderMetadataCorrection(
            tenant_id=tenant_id,
            purchase_order_id=po.id,
            reason=reason,
            fields_changed=changed,
            before_values=before,
            after_values=after,
            created_by_user_id=actor_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return CorrectPurchaseOrderMetadataResult(
            correction_id=row.id,
            purchase_order_id=po.id,
            fields_changed=tuple(changed),
        )

    def _sync_linked_receipt_import(
        self,
        *,
        tenant_id: UUID,
        po: PurchaseOrder,
        fields_changed: list[str],
    ) -> dict[str, str | None] | None:
        """Keep receipt-import site/supplier aligned with a SHA-backed PO header."""
        syncable = {"destination_site_id", "supplier_id"} & set(fields_changed)
        if not syncable or not _receipt_backed(po.po_number):
            return None
        import_id = self._session.scalar(
            select(ReceiptImport.id)
            .join(
                ReceiptDocumentBundle,
                and_(
                    ReceiptDocumentBundle.tenant_id == ReceiptImport.tenant_id,
                    ReceiptDocumentBundle.id == ReceiptImport.source_bundle_id,
                ),
            )
            .where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptDocumentBundle.sha256 == po.po_number.lower(),
            )
            .order_by(ReceiptImport.created_at.desc())
            .limit(1)
        )
        if import_id is None:
            return None
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == import_id,
            )
        )
        if row is None:
            return None

        synced: list[str] = []
        if "destination_site_id" in syncable and row.destination_site_id != po.destination_site_id:
            barn_ok = self._session.scalar(
                select(Barn.id).where(
                    Barn.tenant_id == tenant_id,
                    Barn.id == row.destination_barn_id,
                    Barn.site_id == po.destination_site_id,
                    Barn.is_active.is_(True),
                    Barn.deleted_at.is_(None),
                )
            )
            if barn_ok is None:
                replacement = self._session.scalar(
                    select(Barn.id)
                    .where(
                        Barn.tenant_id == tenant_id,
                        Barn.site_id == po.destination_site_id,
                        Barn.is_active.is_(True),
                        Barn.deleted_at.is_(None),
                    )
                    .order_by(Barn.code.asc())
                    .limit(1)
                )
                if replacement is None:
                    return {
                        "receipt_import_id": str(row.id),
                        "receipt_sync_error": "no_active_barn_on_destination_site",
                    }
                row.destination_barn_id = replacement
                synced.append("destination_barn_id")
            row.destination_site_id = po.destination_site_id
            synced.append("destination_site_id")

        if "supplier_id" in syncable and row.supplier_id != po.supplier_id:
            row.supplier_id = po.supplier_id
            synced.append("supplier_id")

        if not synced:
            return None
        self._session.flush()
        return {
            "receipt_import_id": str(row.id),
            "receipt_fields_synced": ",".join(synced),
        }
