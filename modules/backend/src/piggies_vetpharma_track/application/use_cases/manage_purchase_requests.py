"""Create / decide / cancel / convert purchase requests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.purchase_request import (
    CancelPurchaseRequestRequest,
    ConvertPurchaseRequestLinePricing,
    ConvertPurchaseRequestRequest,
    CreatePurchaseRequestRequest,
    DecidePurchaseRequestRequest,
    PurchaseRequestLineInput,
    PurchaseRequestRepository,
    PurchaseRequestSnapshot,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import (
    PROCUREMENT_APPROVE,
    PROCUREMENT_ORDERS,
    PROCUREMENT_REQUEST_READ,
    PROCUREMENT_REQUESTS,
)
from piggies_vetpharma_track.domain.purchase_request.errors import PurchaseRequestSelfApprovalError
from piggies_vetpharma_track.reference import require_currency


def _reject_self_decision(*, requester_id: UUID, actor_id: UUID) -> None:
    if requester_id == actor_id:
        raise PurchaseRequestSelfApprovalError(
            details={"requested_by_user_id": str(requester_id)},
        )


@dataclass(frozen=True, slots=True)
class PurchaseRequestLineCommand:
    """Product need line; supplier item is chosen later at convert."""

    reference_product_id: UUID
    line_number: int
    qty_requested: Decimal
    qty_uom: str | None = None


@dataclass(frozen=True, slots=True)
class CreatePurchaseRequestCommand:
    """class CreatePurchaseRequestCommand."""

    destination_site_id: UUID
    lines: tuple[PurchaseRequestLineCommand, ...]
    note: str | None = None


class CreatePurchaseRequestHandler:
    """class CreatePurchaseRequestHandler."""

    def __init__(
        self,
        *,
        repo: PurchaseRequestRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreatePurchaseRequestCommand) -> PurchaseRequestSnapshot:
        """function handle."""
        self._authorizer.assert_permission(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=command.destination_site_id),
            ),
            PROCUREMENT_REQUESTS,
        )
        if not command.lines:
            raise ValueError("At least one request line is required")
        try:
            result = self._repo.create(
                tenant_id=context.tenant_id,
                request=CreatePurchaseRequestRequest(
                    destination_site_id=command.destination_site_id,
                    requested_by_user_id=context.user_id,
                    note=command.note,
                    lines=tuple(
                        PurchaseRequestLineInput(
                            reference_product_id=line.reference_product_id,
                            line_number=line.line_number,
                            qty_requested=line.qty_requested,
                            qty_uom=line.qty_uom,
                        )
                        for line in command.lines
                    ),
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class ListPurchaseRequestsCommand:
    """class ListPurchaseRequestsCommand."""

    limit: int = 50
    cursor: str | None = None
    status: str | None = None


class ListPurchaseRequestsHandler:
    """List requests for callers who raise or approve them."""

    def __init__(
        self,
        *,
        repo: PurchaseRequestRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListPurchaseRequestsCommand,
    ) -> PageResult[PurchaseRequestSnapshot]:
        """List only sites where the caller holds a request-read capability."""
        self._authorizer.assert_any_permission_any_site(context, tuple(PROCUREMENT_REQUEST_READ))
        site_scope = self._authorizer.sites_with_any_permission(context, tuple(PROCUREMENT_REQUEST_READ))
        return self._repo.list(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            status=command.status,
            destination_site_ids=site_scope,
        )


@dataclass(frozen=True, slots=True)
class GetPurchaseRequestCommand:
    """class GetPurchaseRequestCommand."""

    request_id: UUID


class GetPurchaseRequestHandler:
    """Return one request when the caller can raise or approve at its site."""

    def __init__(
        self,
        *,
        repo: PurchaseRequestRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: GetPurchaseRequestCommand) -> PurchaseRequestSnapshot:
        """Load the request, then require requests or approve at the destination site."""
        snapshot = self._repo.get(tenant_id=context.tenant_id, request_id=command.request_id)
        self._authorizer.assert_any_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            tuple(PROCUREMENT_REQUEST_READ),
        )
        return snapshot


@dataclass(frozen=True, slots=True)
class DecidePurchaseRequestCommand:
    """class DecidePurchaseRequestCommand."""

    request_id: UUID
    expected_version: int
    decided_at: datetime


class ApprovePurchaseRequestHandler:
    """class ApprovePurchaseRequestHandler."""

    def __init__(
        self,
        *,
        repo: PurchaseRequestRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: DecidePurchaseRequestCommand) -> PurchaseRequestSnapshot:
        """Approve when the actor is not the requester (SoD)."""
        current = self._repo.get(tenant_id=context.tenant_id, request_id=command.request_id)
        self._authorizer.assert_permission(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=current.destination_site_id),
            ),
            PROCUREMENT_APPROVE,
        )
        _reject_self_decision(
            requester_id=current.requested_by_user_id,
            actor_id=context.user_id,
        )
        try:
            result = self._repo.approve(
                tenant_id=context.tenant_id,
                request=DecidePurchaseRequestRequest(
                    request_id=command.request_id,
                    expected_version=command.expected_version,
                    decided_at=command.decided_at,
                    decided_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


class RejectPurchaseRequestHandler:
    """class RejectPurchaseRequestHandler."""

    def __init__(
        self,
        *,
        repo: PurchaseRequestRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: DecidePurchaseRequestCommand) -> PurchaseRequestSnapshot:
        """Reject when the actor is not the requester (SoD)."""
        current = self._repo.get(tenant_id=context.tenant_id, request_id=command.request_id)
        self._authorizer.assert_permission(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=current.destination_site_id),
            ),
            PROCUREMENT_APPROVE,
        )
        _reject_self_decision(
            requester_id=current.requested_by_user_id,
            actor_id=context.user_id,
        )
        try:
            result = self._repo.reject(
                tenant_id=context.tenant_id,
                request=DecidePurchaseRequestRequest(
                    request_id=command.request_id,
                    expected_version=command.expected_version,
                    decided_at=command.decided_at,
                    decided_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class CancelPurchaseRequestCommand:
    """class CancelPurchaseRequestCommand."""

    request_id: UUID
    expected_version: int
    cancelled_at: datetime


class CancelPurchaseRequestHandler:
    """class CancelPurchaseRequestHandler."""

    def __init__(
        self,
        *,
        repo: PurchaseRequestRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CancelPurchaseRequestCommand) -> PurchaseRequestSnapshot:
        """function handle."""
        current = self._repo.get(tenant_id=context.tenant_id, request_id=command.request_id)
        # Requester, approver, or inventory_manager at site may cancel.
        self._authorizer.assert_permission(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=current.destination_site_id),
            ),
            PROCUREMENT_REQUESTS,
        )
        try:
            result = self._repo.cancel(
                tenant_id=context.tenant_id,
                request=CancelPurchaseRequestRequest(
                    request_id=command.request_id,
                    expected_version=command.expected_version,
                    cancelled_at=command.cancelled_at,
                    cancelled_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class ConvertLinePricingCommand:
    """Orders role resolves supplier item + price for one request line."""

    line_number: int
    item_id: UUID
    unit_cost: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class ConvertPurchaseRequestCommand:
    """class ConvertPurchaseRequestCommand."""

    request_id: UUID
    expected_version: int
    supplier_id: UUID
    po_number: str
    converted_at: datetime
    line_pricing: tuple[ConvertLinePricingCommand, ...]
    supplier_invoice_ref: str | None = None


class ConvertPurchaseRequestHandler:
    """class ConvertPurchaseRequestHandler."""

    def __init__(
        self,
        *,
        repo: PurchaseRequestRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: ConvertPurchaseRequestCommand) -> PurchaseRequestSnapshot:
        """function handle."""
        current = self._repo.get(tenant_id=context.tenant_id, request_id=command.request_id)
        self._authorizer.assert_permission(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=current.destination_site_id),
            ),
            PROCUREMENT_ORDERS,
        )
        try:
            result = self._repo.convert_to_purchase_order(
                tenant_id=context.tenant_id,
                request=ConvertPurchaseRequestRequest(
                    request_id=command.request_id,
                    expected_version=command.expected_version,
                    supplier_id=command.supplier_id,
                    po_number=command.po_number,
                    converted_at=command.converted_at,
                    converted_by_user_id=context.user_id,
                    supplier_invoice_ref=command.supplier_invoice_ref,
                    line_pricing=tuple(
                        ConvertPurchaseRequestLinePricing(
                            line_number=line.line_number,
                            item_id=line.item_id,
                            unit_cost=line.unit_cost,
                            currency=require_currency(line.currency),
                        )
                        for line in command.line_pricing
                    ),
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
