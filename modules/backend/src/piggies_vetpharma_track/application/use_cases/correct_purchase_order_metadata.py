"""Audited purchase-order header corrections (phase 1)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import ProcurementRepository
from piggies_vetpharma_track.application.ports.purchase_order_metadata_correction import (
    CorrectPurchaseOrderMetadataRequest,
    CorrectPurchaseOrderMetadataResult,
    PurchaseOrderCorrectionSearchHit,
    PurchaseOrderCorrectionSearchQuery,
    PurchaseOrderMetadataCorrectionQuery,
    PurchaseOrderMetadataCorrector,
    RestorePurchaseOrderRequest,
    SoftDeletePurchaseOrderRequest,
)
from piggies_vetpharma_track.application.ports.receipt_intelligence import ReceiptImportRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import LEDGER_CORRECT

_SHA_PO = re.compile(r"^[a-f0-9]{64}$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class SearchPurchaseOrdersForCorrectionCommand:
    q: str
    limit: int = 20


class SearchPurchaseOrdersForCorrectionHandler:
    def __init__(
        self,
        *,
        query: PurchaseOrderMetadataCorrectionQuery,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._query = query
        self._authorizer = authorizer

    def handle(
        self,
        context: AuthContext,
        command: SearchPurchaseOrdersForCorrectionCommand,
    ) -> tuple[PurchaseOrderCorrectionSearchHit, ...]:
        q = command.q.strip()
        if len(q) < 1:
            return ()

        site_ids = self._authorizer.sites_with_any_permission(context, (LEDGER_CORRECT,))
        if site_ids is not None and not site_ids:
            return ()

        return self._query.search(
            tenant_id=context.tenant_id,
            query=PurchaseOrderCorrectionSearchQuery(
                q=q,
                site_ids=site_ids,
                limit=command.limit,
            ),
        )


@dataclass(frozen=True, slots=True)
class CorrectPurchaseOrderMetadataCommand:
    purchase_order_id: UUID
    reason: str
    destination_site_id: UUID | None = None
    supplier_id: UUID | None = None
    invoice_date: date | None = None
    supplier_invoice_ref: str | None = None
    fields: frozenset[str] = frozenset()


class CorrectPurchaseOrderMetadataHandler:
    def __init__(
        self,
        *,
        corrector: PurchaseOrderMetadataCorrector,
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
        *,
        context: AuthContext,
        command: CorrectPurchaseOrderMetadataCommand,
    ) -> CorrectPurchaseOrderMetadataResult:
        existing = self._orders.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=existing.destination_site_id),
            ),
            LEDGER_CORRECT,
        )
        if (
            "destination_site_id" in command.fields
            and command.destination_site_id is not None
            and command.destination_site_id != existing.destination_site_id
        ):
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(
                    location=LocationScopeRef(site_id=command.destination_site_id),
                ),
                LEDGER_CORRECT,
            )
        try:
            result = self._corrector.correct(
                tenant_id=context.tenant_id,
                actor_user_id=context.user_id,
                request=CorrectPurchaseOrderMetadataRequest(
                    purchase_order_id=command.purchase_order_id,
                    reason=command.reason,
                    destination_site_id=command.destination_site_id,
                    supplier_id=command.supplier_id,
                    invoice_date=command.invoice_date,
                    supplier_invoice_ref=command.supplier_invoice_ref,
                    fields=command.fields,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class SoftDeletePurchaseOrderCommand:
    purchase_order_id: UUID
    reason: str


class SoftDeletePurchaseOrderHandler:
    """Audited soft-delete (cancel) under ``ledger.correct``."""

    def __init__(
        self,
        *,
        corrector: PurchaseOrderMetadataCorrector,
        orders: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        imports: ReceiptImportRepository | None = None,
    ) -> None:
        self._corrector = corrector
        self._orders = orders
        self._authorizer = authorizer
        self._uow = uow
        self._imports = imports

    def handle(
        self,
        *,
        context: AuthContext,
        command: SoftDeletePurchaseOrderCommand,
    ) -> CorrectPurchaseOrderMetadataResult:
        existing = self._orders.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=existing.destination_site_id),
            ),
            LEDGER_CORRECT,
        )
        try:
            result = self._corrector.soft_delete(
                tenant_id=context.tenant_id,
                actor_user_id=context.user_id,
                request=SoftDeletePurchaseOrderRequest(
                    purchase_order_id=command.purchase_order_id,
                    reason=command.reason,
                ),
            )
            # Match procurement cancel: close any SHA-backed receipt intake still open.
            if self._imports is not None and _SHA_PO.fullmatch(existing.po_number.strip()):
                self._imports.note_linked_order_cancelled(
                    tenant_id=context.tenant_id,
                    sha256=existing.po_number.strip().lower(),
                )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class RestorePurchaseOrderCommand:
    purchase_order_id: UUID
    reason: str


class RestorePurchaseOrderHandler:
    """Audited restore of a soft-deleted PO under ``ledger.correct``."""

    def __init__(
        self,
        *,
        corrector: PurchaseOrderMetadataCorrector,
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
        *,
        context: AuthContext,
        command: RestorePurchaseOrderCommand,
    ) -> CorrectPurchaseOrderMetadataResult:
        existing = self._orders.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=existing.destination_site_id),
            ),
            LEDGER_CORRECT,
        )
        try:
            result = self._corrector.restore(
                tenant_id=context.tenant_id,
                actor_user_id=context.user_id,
                request=RestorePurchaseOrderRequest(
                    purchase_order_id=command.purchase_order_id,
                    reason=command.reason,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
