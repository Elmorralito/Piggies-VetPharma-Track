"""Supplier and purchase-order list/write use cases (FR-3.1 / FR-3.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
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
    SupplierContactRecord,
    SupplierIdentifierTypeRecord,
    SupplierSnapshot,
    UpdateSupplierRequest,
)
from piggies_vetpharma_track.application.ports.purchase_order_auto_receiver import PurchaseOrderAutoReceiver
from piggies_vetpharma_track.application.ports.receipt_intelligence import ReceiptImportRepository
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.materialize_receipt_pending_products import (
    materialize_pending_products,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import (
    PROCUREMENT_ORDERS,
    PROCUREMENT_PO_READ,
    PROCUREMENT_SUPPLIER_READ,
    SUPPLIERS_MANAGE,
)
from piggies_vetpharma_track.domain.procurement.event_dating import (
    default_order_event_time,
    is_receipt_backed_po_number,
)
from piggies_vetpharma_track.domain.procurement.supplier_profile import (
    SupplierContactDraft,
    prepare_identification_number,
    prepare_industry,
    prepare_supplier_contacts,
)
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    DEFAULT_TOTAL_FORMULA,
    ReceiptTotalFormula,
)
from piggies_vetpharma_track.reference import require_currency

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
        SqlAlchemyCatalogRepository,
    )


@dataclass(frozen=True, slots=True)
class ListSuppliersCommand:
    """class ListSuppliersCommand."""

    limit: int = 50
    cursor: str | None = None
    include_profile: bool = False


@dataclass(frozen=True, slots=True)
class SupplierDirectory:
    """One supplier page plus industries already used in the tenant."""

    page: PageResult[SupplierSnapshot]
    industries: tuple[str, ...]
    identifier_types: tuple[SupplierIdentifierTypeRecord, ...] = ()


class ListSuppliersHandler:
    """List suppliers for catalog, supplier admin, orders, receive, or receipt intake."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: ListSuppliersCommand) -> SupplierDirectory:
        """Reject callers with no supplier-read grant."""
        self._authorizer.assert_any_permission_any_site(context, tuple(PROCUREMENT_SUPPLIER_READ))
        page = self._repo.list_suppliers(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            include_profile=command.include_profile,
        )
        industries: tuple[str, ...] = ()
        identifier_types: tuple[SupplierIdentifierTypeRecord, ...] = ()
        if command.include_profile:
            industries = self._repo.list_supplier_industries(tenant_id=context.tenant_id)
            identifier_types = self._repo.list_supplier_identifier_types(tenant_id=context.tenant_id)
        return SupplierDirectory(page=page, industries=industries, identifier_types=identifier_types)


def _contact_drafts(contacts: tuple[SupplierContactRecord, ...]) -> tuple[SupplierContactDraft, ...]:
    return tuple(
        SupplierContactDraft(
            name=contact.name,
            phone=contact.phone,
            email=contact.email,
            webpage=contact.webpage,
            is_primary=contact.is_primary,
        )
        for contact in contacts
    )


def _contact_records(contacts: tuple[SupplierContactDraft, ...]) -> tuple[SupplierContactRecord, ...]:
    return tuple(
        SupplierContactRecord(
            name=contact.name,
            phone=contact.phone,
            email=contact.email,
            webpage=contact.webpage,
            is_primary=contact.is_primary,
        )
        for contact in contacts
    )


@dataclass(frozen=True, slots=True)
class CreateSupplierCommand:
    """class CreateSupplierCommand."""

    code: str
    name: str
    identification_number: str | None = None
    industry: str | None = None
    contacts: tuple[SupplierContactRecord, ...] = ()
    identifier_type_id: UUID | None = None
    receipt_total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA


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
        self._authorizer.assert_any_permission_any_site(context, (SUPPLIERS_MANAGE,))
        try:
            result = self._repo.create_supplier(
                tenant_id=context.tenant_id,
                request=CreateSupplierRequest(
                    code=command.code,
                    name=command.name,
                    created_by_user_id=context.user_id,
                    identification_number=prepare_identification_number(command.identification_number),
                    industry=prepare_industry(command.industry),
                    contacts=_contact_records(prepare_supplier_contacts(_contact_drafts(command.contacts))),
                    identifier_type_id=command.identifier_type_id,
                    receipt_total_formula=command.receipt_total_formula,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class UpdateSupplierCommand:  # pylint: disable=too-many-instance-attributes
    """Partial update for an existing supplier."""

    supplier_id: UUID
    name: str | None = None
    is_active: bool | None = None
    identification_number: str | None = None
    set_identification_number: bool = False
    industry: str | None = None
    set_industry: bool = False
    contacts: tuple[SupplierContactRecord, ...] | None = None
    identifier_type_id: UUID | None = None
    set_identifier_type: bool = False
    receipt_total_formula: ReceiptTotalFormula | None = None


class UpdateSupplierHandler:
    """Update supplier name/active flag; requires suppliers.manage."""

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
        self._authorizer.assert_any_permission_any_site(context, (SUPPLIERS_MANAGE,))
        try:
            contacts = None
            if command.contacts is not None:
                contacts = _contact_records(prepare_supplier_contacts(_contact_drafts(command.contacts)))
            identification_number = None
            if command.set_identification_number:
                identification_number = prepare_identification_number(command.identification_number)
            industry = None
            if command.set_industry:
                industry = prepare_industry(command.industry)
            result = self._repo.update_supplier(
                tenant_id=context.tenant_id,
                supplier_id=command.supplier_id,
                request=UpdateSupplierRequest(
                    name=command.name,
                    is_active=command.is_active,
                    identification_number=identification_number,
                    set_identification_number=command.set_identification_number,
                    industry=industry,
                    set_industry=command.set_industry,
                    contacts=contacts,
                    identifier_type_id=command.identifier_type_id,
                    set_identifier_type=command.set_identifier_type,
                    receipt_total_formula=command.receipt_total_formula,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


@dataclass(frozen=True, slots=True)
class DeleteSupplierCommand:
    """Hard-delete one unused supplier."""

    supplier_id: UUID


class DeleteSupplierHandler:
    """Hard-delete a supplier with no dependents; requires suppliers.manage."""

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

    def handle(self, *, context: AuthContext, command: DeleteSupplierCommand) -> None:
        """Require suppliers.manage, then delete when no blockers exist."""
        self._authorizer.assert_any_permission_any_site(context, (SUPPLIERS_MANAGE,))
        try:
            self._repo.delete_supplier(
                tenant_id=context.tenant_id,
                supplier_id=command.supplier_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise


@dataclass(frozen=True, slots=True)
class ListPurchaseOrdersCommand:
    """class ListPurchaseOrdersCommand."""

    limit: int = 50
    cursor: str | None = None
    include_lines: bool = False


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
        """Reject callers with neither orders nor receive permission, and scope to granted sites."""
        self._authorizer.assert_any_permission_any_site(context, tuple(PROCUREMENT_PO_READ))
        allowed_sites = self._authorizer.sites_with_any_permission(context, tuple(PROCUREMENT_PO_READ))
        return self._repo.list_purchase_orders(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            include_lines=command.include_lines,
            site_ids=allowed_sites,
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
    invoice_date: date | None = None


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
                    invoice_date=command.invoice_date,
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
    invoice_date: date | None = None
    destination_site_id: UUID | None = None
    fields: frozenset[str] = frozenset()


class UpdateDraftPurchaseOrderHandler:
    """Update draft PO invoice ref / site before confirm."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        imports: ReceiptImportRepository | None = None,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow
        self._imports = imports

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
                PROCUREMENT_ORDERS,
            )
        try:
            if (
                self._imports is not None
                and "destination_site_id" in command.fields
                and command.destination_site_id is not None
            ):
                self._sync_linked_receipt_destination(
                    context=context,
                    po_number=existing.po_number,
                    destination_site_id=command.destination_site_id,
                )
            result = self._repo.update_draft_purchase_order(
                tenant_id=context.tenant_id,
                purchase_order_id=command.purchase_order_id,
                supplier_invoice_ref=command.supplier_invoice_ref,
                invoice_date=command.invoice_date,
                destination_site_id=command.destination_site_id,
                fields=command.fields,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result

    def _sync_linked_receipt_destination(
        self,
        *,
        context: AuthContext,
        po_number: str,
        destination_site_id: UUID,
    ) -> None:
        """Keep a receipt-backed import on the same site as its draft order."""
        assert self._imports is not None
        import_id = self._imports.find_import_id_by_document_sha256(
            tenant_id=context.tenant_id,
            sha256=po_number,
        )
        if import_id is None:
            return
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=import_id)
        barn_id = self._imports.resolve_barn_for_site(
            tenant_id=context.tenant_id,
            destination_site_id=destination_site_id,
            preferred_barn_id=snapshot.destination_barn_id,
        )
        self._imports.set_destination(
            tenant_id=context.tenant_id,
            receipt_import_id=import_id,
            destination_site_id=destination_site_id,
            destination_barn_id=barn_id,
        )


@dataclass(frozen=True, slots=True)
class ConfirmPurchaseOrderCommand:
    """class ConfirmPurchaseOrderCommand."""

    purchase_order_id: UUID
    # None → resolved by the handler: invoice date for receipt-backed orders, else now.
    confirmed_at: datetime | None = None


class ConfirmPurchaseOrderHandler:
    """class ConfirmPurchaseOrderHandler."""

    def __init__(
        self,
        *,
        repo: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        imports: ReceiptImportRepository | None = None,
        settings: TenantSettingsRepository | None = None,
        auto_receiver: PurchaseOrderAutoReceiver | None = None,
        catalog: SqlAlchemyCatalogRepository | None = None,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow
        self._imports = imports
        self._settings = settings
        self._auto_receiver = auto_receiver
        self._catalog = catalog

    def handle(self, *, context: AuthContext, command: ConfirmPurchaseOrderCommand) -> PurchaseOrderDetail:
        """Confirm the order. Materializes staged new products atomically before confirming."""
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
        confirmed_at = command.confirmed_at or default_order_event_time(
            po_number=existing.po_number,
            invoice_date=existing.invoice_date,
        )
        try:
            if (
                self._imports is not None
                and self._catalog is not None
                and is_receipt_backed_po_number(existing.po_number)
            ):
                materialize_pending_products(
                    tenant_id=context.tenant_id,
                    actor_user_id=context.user_id,
                    purchase_order_id=command.purchase_order_id,
                    po_number=existing.po_number,
                    supplier_id=existing.supplier_id,
                    existing_line_numbers=tuple(line.line_number for line in existing.lines),
                    imports=self._imports,
                    orders=self._repo,
                    catalog=self._catalog,
                )
            result = self._repo.confirm_purchase_order(
                tenant_id=context.tenant_id,
                purchase_order_id=command.purchase_order_id,
                confirmed_at=confirmed_at,
            )
            if self._imports is not None and is_receipt_backed_po_number(result.po_number):
                self._imports.note_linked_order_confirmed(
                    tenant_id=context.tenant_id,
                    sha256=result.po_number,
                )
            if self._auto_receiver is not None and self._receives_automatically(context):
                self._auto_receiver.receive_all(
                    tenant_id=context.tenant_id,
                    purchase_order_id=command.purchase_order_id,
                    received_at=confirmed_at,
                    actor_user_id=context.user_id,
                )
                result = self._repo.get_purchase_order(
                    tenant_id=context.tenant_id,
                    purchase_order_id=command.purchase_order_id,
                )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result

    def _receives_automatically(self, context: AuthContext) -> bool:
        if self._settings is None:
            return False
        return not self._settings.get(tenant_id=context.tenant_id).procurement_receive_enabled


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
        imports: ReceiptImportRepository | None = None,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow
        self._imports = imports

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
            if self._imports is not None and is_receipt_backed_po_number(result.po_number):
                self._imports.note_linked_order_cancelled(
                    tenant_id=context.tenant_id,
                    sha256=result.po_number,
                )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
