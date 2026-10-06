"""Supplier and purchase-order list/write use cases (FR-3.1 / FR-3.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.procurement import (
    CreatePurchaseOrderRequest,
    CreateSupplierRequest,
    ProcurementRepository,
    PurchaseOrderDetail,
    PurchaseOrderLineInput,
    PurchaseOrderSummary,
    SupplierSnapshot,
    UpdateSupplierRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import (
    PROCUREMENT_ORDERS,
    PROCUREMENT_PO_READ,
    PROCUREMENT_SUPPLIER_READ,
)
from piggies_vetpharma_track.reference import require_currency


@dataclass(frozen=True, slots=True)
class ListSuppliersCommand:
    """class ListSuppliersCommand."""

    limit: int = 50
    cursor: str | None = None


class ListSuppliersHandler:
    """List suppliers for callers who order, receive, or intake receipts."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: ListSuppliersCommand) -> PageResult[SupplierSnapshot]:
        """Reject callers with no procurement or receipt-intake grant."""
        self._authorizer.assert_any_permission_any_site(context, tuple(PROCUREMENT_SUPPLIER_READ))
        return self._repo.list_suppliers(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
        )


@dataclass(frozen=True, slots=True)
class CreateSupplierCommand:
    """class CreateSupplierCommand."""

    code: str
    name: str


class CreateSupplierHandler:
    """class CreateSupplierHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateSupplierCommand) -> SupplierSnapshot:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            PROCUREMENT_ORDERS,
        )
        try:
            result = self._repo.create_supplier(
                tenant_id=context.tenant_id,
                request=CreateSupplierRequest(
                    code=command.code,
                    name=command.name,
                    created_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdateSupplierCommand:
    """Partial update for an existing supplier."""

    supplier_id: UUID
    name: str | None = None
    is_active: bool | None = None


class UpdateSupplierHandler:
    """Update supplier name/active flag; requires any-site ledger write."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: UpdateSupplierCommand) -> SupplierSnapshot:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            PROCUREMENT_ORDERS,
        )
        try:
            result = self._repo.update_supplier(
                tenant_id=context.tenant_id,
                supplier_id=command.supplier_id,
                request=UpdateSupplierRequest(name=command.name, is_active=command.is_active),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class ListPurchaseOrdersCommand:
    """class ListPurchaseOrdersCommand."""

    limit: int = 50
    cursor: str | None = None


class ListPurchaseOrdersHandler:
    """List POs for callers who place orders or receive at a site."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: ListPurchaseOrdersCommand) -> PageResult[PurchaseOrderSummary]:
        """Reject callers with neither orders nor receive permission."""
        self._authorizer.assert_any_permission_any_site(context, tuple(PROCUREMENT_PO_READ))
        return self._repo.list_purchase_orders(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
        )


@dataclass(frozen=True, slots=True)
class GetPurchaseOrderCommand:
    """class GetPurchaseOrderCommand."""

    purchase_order_id: UUID


class GetPurchaseOrderHandler:
    """Return one PO when the caller can order or receive at its destination site."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: GetPurchaseOrderCommand) -> PurchaseOrderDetail:
        """Load the PO, then require orders or receive at the destination site."""
        detail = self._repo.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_any_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=detail.destination_site_id)),
            tuple(PROCUREMENT_PO_READ),
        )
        return detail


@dataclass(frozen=True, slots=True)
class CreatePurchaseOrderLineCommand:
    """class CreatePurchaseOrderLineCommand."""

    item_id: UUID
    line_number: int
    qty_ordered: Decimal
    qty_uom: str
    unit_cost: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class CreatePurchaseOrderCommand:
    """class CreatePurchaseOrderCommand."""

    supplier_id: UUID
    destination_site_id: UUID
    po_number: str
    lines: tuple[CreatePurchaseOrderLineCommand, ...]
    supplier_invoice_ref: str | None = None


class CreatePurchaseOrderHandler:
    """class CreatePurchaseOrderHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreatePurchaseOrderCommand) -> PurchaseOrderDetail:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=command.destination_site_id),
            ),
            PROCUREMENT_ORDERS,
        )
        lines = tuple(
            PurchaseOrderLineInput(
                item_id=line.item_id,
                line_number=line.line_number,
                qty_ordered=line.qty_ordered,
                qty_uom=line.qty_uom,
                unit_cost=line.unit_cost,
                currency=require_currency(line.currency),
            )
            for line in command.lines
        )
        try:
            result = self._repo.create_purchase_order(
                tenant_id=context.tenant_id,
                request=CreatePurchaseOrderRequest(
                    supplier_id=command.supplier_id,
                    destination_site_id=command.destination_site_id,
                    po_number=command.po_number,
                    lines=lines,
                    supplier_invoice_ref=command.supplier_invoice_ref,
                    created_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdateDraftPurchaseOrderCommand:
    """Update mutable draft PO fields (unconfirmed only)."""

    purchase_order_id: UUID
    supplier_invoice_ref: str | None = None


class UpdateDraftPurchaseOrderHandler:
    """Update draft PO invoice ref before confirm."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: UpdateDraftPurchaseOrderCommand) -> PurchaseOrderDetail:
        """function handle."""
        existing = self._repo.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=existing.destination_site_id),
            ),
            PROCUREMENT_ORDERS,
        )
        try:
            result = self._repo.update_draft_purchase_order(
                tenant_id=context.tenant_id,
                purchase_order_id=command.purchase_order_id,
                supplier_invoice_ref=command.supplier_invoice_ref,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class ConfirmPurchaseOrderCommand:
    """class ConfirmPurchaseOrderCommand."""

    purchase_order_id: UUID
    confirmed_at: datetime


class ConfirmPurchaseOrderHandler:
    """class ConfirmPurchaseOrderHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: ConfirmPurchaseOrderCommand) -> PurchaseOrderDetail:
        """function handle."""
        existing = self._repo.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=existing.destination_site_id),
            ),
            PROCUREMENT_ORDERS,
        )
        try:
            result = self._repo.confirm_purchase_order(
                tenant_id=context.tenant_id,
                purchase_order_id=command.purchase_order_id,
                confirmed_at=command.confirmed_at,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class CancelPurchaseOrderLineCommand:
    """class CancelPurchaseOrderLineCommand."""

    purchase_order_id: UUID
    line_id: UUID
    cancelled_at: datetime


class CancelPurchaseOrderLineHandler:
    """class CancelPurchaseOrderLineHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CancelPurchaseOrderLineCommand) -> PurchaseOrderDetail:
        """function handle."""
        existing = self._repo.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=existing.destination_site_id),
            ),
            PROCUREMENT_ORDERS,
        )
        try:
            result = self._repo.cancel_purchase_order_line(
                tenant_id=context.tenant_id,
                purchase_order_id=command.purchase_order_id,
                line_id=command.line_id,
                cancelled_at=command.cancelled_at,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class CancelPurchaseOrderCommand:
    """class CancelPurchaseOrderCommand."""

    purchase_order_id: UUID
    cancelled_at: datetime


class CancelPurchaseOrderHandler:
    """class CancelPurchaseOrderHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CancelPurchaseOrderCommand) -> PurchaseOrderDetail:
        """function handle."""
        existing = self._repo.get_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(site_id=existing.destination_site_id),
            ),
            PROCUREMENT_ORDERS,
        )
        try:
            result = self._repo.cancel_purchase_order(
                tenant_id=context.tenant_id,
                purchase_order_id=command.purchase_order_id,
                cancelled_at=command.cancelled_at,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
