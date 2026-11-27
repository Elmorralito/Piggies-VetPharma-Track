"""Collection GET use cases for transfers, counts, and replenishment."""

from __future__ import annotations

from dataclasses import dataclass, replace
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    InventoryCountSnapshot,
    InventoryCountWriter,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.replenishment_request import (
    ReplenishmentRequestSnapshot,
    ReplenishmentRequestWriter,
)
from piggies_vetpharma_track.application.ports.stock_policy import StockPolicySnapshot, StockPolicyWriter
from piggies_vetpharma_track.application.ports.stock_transfer import (
    StockTransferSnapshot,
    StockTransferWriter,
)
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import (
    COUNTS_READ,
    REPLENISHMENT_APPROVE,
    REPLENISHMENT_READ,
    TRANSFERS_READ,
)

_REPLENISHMENT_READ_PERMS = (REPLENISHMENT_READ, REPLENISHMENT_APPROVE)


@dataclass(frozen=True, slots=True)
class ListTransfersCommand:
    """class ListTransfersCommand."""

    limit: int = 50
    cursor: str | None = None
    status: str | None = None


class ListTransfersHandler:
    """List stock transfers scoped to sites where the caller holds ``transfers.read``."""

    def __init__(
        self,
        *,
        writer: StockTransferWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListTransfersCommand,
    ) -> PageResult[StockTransferSnapshot]:
        """function handle."""
        page = self._writer.list(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            status=command.status,
        )
        filtered = self._authorizer.filter_by_bin_sites(
            context,
            permissions=(TRANSFERS_READ,),
            items=page.items,
            bin_ids_of=lambda row: (row.route.source_bin_id, row.route.destination_bin_id),
        )
        return replace(page, items=filtered)


@dataclass(frozen=True, slots=True)
class GetTransferCommand:
    """class GetTransferCommand."""

    transfer_id: UUID


class GetTransferHandler:
    """Return one stock transfer when the caller holds ``transfers.read`` at either endpoint."""

    def __init__(
        self,
        *,
        writer: StockTransferWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: GetTransferCommand) -> StockTransferSnapshot:
        """function handle."""
        snapshot = self._writer.get(tenant_id=context.tenant_id, transfer_id=command.transfer_id)
        try:
            self._authorizer.assert_permission(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=snapshot.route.source_bin_id)),
                TRANSFERS_READ,
            )
        except AuthorizationError:
            self._authorizer.assert_permission(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=snapshot.route.destination_bin_id)),
                TRANSFERS_READ,
            )
        return snapshot


@dataclass(frozen=True, slots=True)
class ListCountsCommand:
    """class ListCountsCommand."""

    limit: int = 50
    cursor: str | None = None
    status: str | None = None


class ListCountsHandler:
    """List inventory counts scoped to sites where the caller holds ``counts.read``."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListCountsCommand,
    ) -> PageResult[InventoryCountSnapshot]:
        """function handle."""
        page = self._writer.list(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            status=command.status,
        )
        filtered = self._authorizer.filter_by_bin_sites(
            context,
            permissions=(COUNTS_READ,),
            items=page.items,
            bin_ids_of=lambda row: (row.bin_id,),
        )
        return replace(page, items=filtered)


@dataclass(frozen=True, slots=True)
class GetCountCommand:
    """class GetCountCommand."""

    count_id: UUID


class GetCountHandler:
    """Return one inventory count when the caller holds ``counts.read`` at its bin's site."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: GetCountCommand) -> InventoryCountSnapshot:
        """function handle."""
        snapshot = self._writer.get(tenant_id=context.tenant_id, count_id=command.count_id)
        self._authorizer.assert_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=snapshot.bin_id)),
            COUNTS_READ,
        )
        return snapshot


@dataclass(frozen=True, slots=True)
class ListReplenishmentRequestsCommand:
    """class ListReplenishmentRequestsCommand."""

    limit: int = 50
    cursor: str | None = None
    status: str | None = None


class ListReplenishmentRequestsHandler:
    """List replenishment requests scoped to sites where caller can read or approve them."""

    def __init__(
        self,
        *,
        writer: ReplenishmentRequestWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListReplenishmentRequestsCommand,
    ) -> PageResult[ReplenishmentRequestSnapshot]:
        """function handle."""
        page = self._writer.list(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            status=command.status,
        )
        filtered = self._authorizer.filter_by_bin_sites(
            context,
            permissions=_REPLENISHMENT_READ_PERMS,
            items=page.items,
            bin_ids_of=lambda row: (row.bin_id,),
        )
        return replace(page, items=filtered)


@dataclass(frozen=True, slots=True)
class GetReplenishmentRequestCommand:
    """class GetReplenishmentRequestCommand."""

    request_id: UUID


class GetReplenishmentRequestHandler:
    """Return one replenishment request when caller can read or approve at its bin's site."""

    def __init__(
        self,
        *,
        writer: ReplenishmentRequestWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: GetReplenishmentRequestCommand) -> ReplenishmentRequestSnapshot:
        """function handle."""
        snapshot = self._writer.get(tenant_id=context.tenant_id, request_id=command.request_id)
        self._authorizer.assert_any_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=snapshot.bin_id)),
            _REPLENISHMENT_READ_PERMS,
        )
        return snapshot


@dataclass(frozen=True, slots=True)
class ListStockPoliciesCommand:
    """class ListStockPoliciesCommand."""

    bin_id: UUID | None = None
    item_id: UUID | None = None


class ListStockPoliciesHandler:
    """List reorder policies scoped to sites where caller can read or approve replenishment."""

    def __init__(
        self,
        *,
        writer: StockPolicyWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: ListStockPoliciesCommand) -> tuple[StockPolicySnapshot, ...]:
        """function handle."""
        if command.bin_id is not None:
            self._authorizer.assert_any_permission(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
                _REPLENISHMENT_READ_PERMS,
            )
        rows = self._writer.list(
            tenant_id=context.tenant_id,
            bin_id=command.bin_id,
            item_id=command.item_id,
        )
        return self._authorizer.filter_by_bin_sites(
            context,
            permissions=_REPLENISHMENT_READ_PERMS,
            items=rows,
            bin_ids_of=lambda row: (row.bin_id,),
        )
