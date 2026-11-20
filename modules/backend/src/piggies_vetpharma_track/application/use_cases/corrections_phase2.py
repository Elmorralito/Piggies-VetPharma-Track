"""PO line + transfer corrections (phase 2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import ProcurementRepository
from piggies_vetpharma_track.application.ports.purchase_order_line_metadata_correction import (
    CorrectPurchaseOrderLineRequest,
    CorrectPurchaseOrderLineResult,
    PurchaseOrderLineCorrectionReader,
    PurchaseOrderLineCorrectionView,
    PurchaseOrderLineMetadataCorrector,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.stock_transfer import StockTransferWriter
from piggies_vetpharma_track.application.ports.stock_transfer_metadata_correction import (
    CorrectStockTransferMetadataRequest,
    CorrectStockTransferMetadataResult,
    StockTransferMetadataCorrectionQuery,
    StockTransferMetadataCorrector,
    TransferCorrectionSearchHit,
    TransferCorrectionSearchQuery,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.permissions import LEDGER_CORRECT
from piggies_vetpharma_track.domain.identity.roles import ROLE_LEDGER_WRITER, ROLE_TENANT_ADMIN


@dataclass(frozen=True, slots=True)
class ListPurchaseOrderLinesForCorrectionCommand:
    purchase_order_id: UUID


class ListPurchaseOrderLinesForCorrectionHandler:
    def __init__(
        self,
        *,
        reader: PurchaseOrderLineCorrectionReader,
        orders: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._reader = reader
        self._orders = orders
        self._authorizer = authorizer

    def handle(
        self,
        context: AuthContext,
        command: ListPurchaseOrderLinesForCorrectionCommand,
    ) -> tuple[PurchaseOrderLineCorrectionView, ...]:
        detail = self._orders.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=detail.destination_site_id)),
            LEDGER_CORRECT,
        )
        return self._reader.list_lines_for_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )


@dataclass(frozen=True, slots=True)
class CorrectPurchaseOrderLineCommand:  # pylint: disable=too-many-instance-attributes
    purchase_order_line_id: UUID
    reason: str
    qty_ordered: Decimal | None = None
    unit_cost: Decimal | None = None
    currency: str | None = None
    qty_uom: str | None = None
    item_id: UUID | None = None
    cancel_line: bool = False
    fields: frozenset[str] = frozenset()


class CorrectPurchaseOrderLineHandler:
    def __init__(
        self,
        *,
        corrector: PurchaseOrderLineMetadataCorrector,
        orders: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._corrector = corrector
        self._orders = orders
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        context: AuthContext,
        command: CorrectPurchaseOrderLineCommand,
    ) -> CorrectPurchaseOrderLineResult:
        anchor = self._orders.get_purchase_order_line_anchor(
            tenant_id=context.tenant_id,
            purchase_order_line_id=command.purchase_order_line_id,
        )
        detail = self._orders.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=anchor.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=detail.destination_site_id)),
            LEDGER_CORRECT,
        )
        try:
            result = self._corrector.correct(
                tenant_id=context.tenant_id,
                actor_user_id=context.user_id,
                request=CorrectPurchaseOrderLineRequest(
                    purchase_order_line_id=command.purchase_order_line_id,
                    reason=command.reason,
                    qty_ordered=command.qty_ordered,
                    unit_cost=command.unit_cost,
                    currency=command.currency,
                    qty_uom=command.qty_uom,
                    item_id=command.item_id,
                    cancel_line=command.cancel_line,
                    fields=command.fields,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class SearchTransfersForCorrectionCommand:
    q: str
    limit: int = 20


class SearchTransfersForCorrectionHandler:
    def __init__(
        self,
        *,
        query: StockTransferMetadataCorrectionQuery,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._query = query
        self._grants = grants

    def handle(
        self,
        context: AuthContext,
        command: SearchTransfersForCorrectionCommand,
    ) -> tuple[TransferCorrectionSearchHit, ...]:
        q = command.q.strip()
        if len(q) < 1:
            return ()
        live = self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        site_ids: tuple[UUID, ...] | None
        if has_tenant_admin(live):
            site_ids = None
        else:
            site_ids = tuple(
                sorted({grant.site_id for grant in live if grant.role_code in {ROLE_LEDGER_WRITER, ROLE_TENANT_ADMIN}})
            )
            if not site_ids:
                return ()
        return self._query.search(
            tenant_id=context.tenant_id,
            query=TransferCorrectionSearchQuery(
                q=q,
                site_ids=site_ids,
                limit=command.limit,
            ),
        )


@dataclass(frozen=True, slots=True)
class CorrectStockTransferMetadataCommand:
    transfer_id: UUID
    reason: str
    destination_bin_id: UUID | None = None
    initiated_at: datetime | None = None
    completed_at: datetime | None = None
    quantity: Decimal | None = None
    fields: frozenset[str] = frozenset()


class CorrectStockTransferMetadataHandler:
    def __init__(
        self,
        *,
        corrector: StockTransferMetadataCorrector,
        transfers: StockTransferWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._corrector = corrector
        self._transfers = transfers
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        context: AuthContext,
        command: CorrectStockTransferMetadataCommand,
    ) -> CorrectStockTransferMetadataResult:
        snapshot = self._transfers.get(tenant_id=context.tenant_id, transfer_id=command.transfer_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=snapshot.route.source_bin_id)),
            LEDGER_CORRECT,
        )
        dest = command.destination_bin_id or snapshot.route.destination_bin_id
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=dest)),
            LEDGER_CORRECT,
        )
        try:
            result = self._corrector.correct(
                tenant_id=context.tenant_id,
                actor_user_id=context.user_id,
                request=CorrectStockTransferMetadataRequest(
                    transfer_id=command.transfer_id,
                    reason=command.reason,
                    destination_bin_id=command.destination_bin_id,
                    initiated_at=command.initiated_at,
                    completed_at=command.completed_at,
                    quantity=command.quantity,
                    fields=command.fields,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
