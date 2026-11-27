"""Feed ration and mill-batch list/write use cases (FR-2.5 / FR-2.6)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.feed_mill import (
    CreateFeedBatchRequest,
    CreateRationRequest,
    FeedBatchSnapshot,
    FeedMillRepository,
    RationDetail,
    RationLineInput,
    RationSummary,
)
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import FEED_MILL_MANAGE, FEED_MILL_READ


@dataclass(frozen=True, slots=True)
class ListRationsCommand:
    """class ListRationsCommand."""

    limit: int = 50
    cursor: str | None = None


class ListRationsHandler:
    """List feed rations for callers holding ``feed_mill.read``."""

    def __init__(
        self,
        *,
        repo: FeedMillRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: ListRationsCommand) -> PageResult[RationSummary]:
        """function handle."""
        self._authorizer.assert_any_permission_any_site(context, (FEED_MILL_READ,))
        return self._repo.list_rations(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
        )


@dataclass(frozen=True, slots=True)
class GetRationCommand:
    """class GetRationCommand."""

    ration_id: UUID


class GetRationHandler:
    """Get a feed ration for callers holding ``feed_mill.read``."""

    def __init__(
        self,
        *,
        repo: FeedMillRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: GetRationCommand) -> RationDetail:
        """function handle."""
        self._authorizer.assert_any_permission_any_site(context, (FEED_MILL_READ,))
        return self._repo.get_ration(tenant_id=context.tenant_id, ration_id=command.ration_id)


@dataclass(frozen=True, slots=True)
class CreateRationLineCommand:
    """class CreateRationLineCommand."""

    item_id: UUID
    pct_inclusion: Decimal


@dataclass(frozen=True, slots=True)
class CreateRationCommand:
    """class CreateRationCommand."""

    name: str
    version: int
    target_stage: str
    lines: tuple[CreateRationLineCommand, ...]


class CreateRationHandler:
    """class CreateRationHandler."""

    def __init__(
        self,
        *,
        repo: FeedMillRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateRationCommand) -> RationDetail:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            FEED_MILL_MANAGE,
        )
        try:
            result = self._repo.create_ration(
                tenant_id=context.tenant_id,
                request=CreateRationRequest(
                    name=command.name,
                    version=command.version,
                    target_stage=command.target_stage,
                    lines=tuple(
                        RationLineInput(item_id=line.item_id, pct_inclusion=line.pct_inclusion)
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
class ListFeedBatchesCommand:
    """class ListFeedBatchesCommand."""

    limit: int = 50
    cursor: str | None = None


class ListFeedBatchesHandler:
    """List feed batches for callers holding ``feed_mill.read``."""

    def __init__(
        self,
        *,
        repo: FeedMillRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, command: ListFeedBatchesCommand) -> PageResult[FeedBatchSnapshot]:
        """function handle."""
        self._authorizer.assert_any_permission_any_site(context, (FEED_MILL_READ,))
        return self._repo.list_batches(
            tenant_id=context.tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
        )


@dataclass(frozen=True, slots=True)
class CreateFeedBatchCommand:
    """class CreateFeedBatchCommand."""

    ration_id: UUID
    lot_code: str
    quantity: Decimal
    quantity_uom: str
    produced_at: datetime


class CreateFeedBatchHandler:
    """class CreateFeedBatchHandler."""

    def __init__(
        self,
        *,
        repo: FeedMillRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateFeedBatchCommand) -> FeedBatchSnapshot:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            FEED_MILL_MANAGE,
        )
        try:
            result = self._repo.create_batch(
                tenant_id=context.tenant_id,
                request=CreateFeedBatchRequest(
                    ration_id=command.ration_id,
                    lot_code=command.lot_code,
                    quantity=command.quantity,
                    quantity_uom=command.quantity_uom,
                    produced_at=command.produced_at,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
