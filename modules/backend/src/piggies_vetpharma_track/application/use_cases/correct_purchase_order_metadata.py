"""Audited purchase-order header corrections (phase 1)."""

from __future__ import annotations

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
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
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
class SearchPurchaseOrdersForCorrectionCommand:
    q: str
    limit: int = 20


class SearchPurchaseOrdersForCorrectionHandler:
    def __init__(
        self,
        *,
        query: PurchaseOrderMetadataCorrectionQuery,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._query = query
        self._grants = grants

    def handle(
        self,
        context: AuthContext,
        command: SearchPurchaseOrdersForCorrectionCommand,
    ) -> tuple[PurchaseOrderCorrectionSearchHit, ...]:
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
