"""SQLAlchemy adapter: versioned replenishment approvals and dispatch (FR-7.2 / FR-7.3)."""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.replenishment_request import (
    ApproveReplenishmentRequestRequest,
    DispatchReplenishmentRequestRequest,
    RejectReplenishmentRequestRequest,
    ReplenishmentRequestSnapshot,
)
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.domain.replenishment import (
    STATUS_APPROVED,
    STATUS_DISPATCHED,
    STATUS_REJECTED,
    assert_can_approve,
    assert_can_dispatch,
    assert_can_reject,
    next_version_after_decision,
)
from piggies_vetpharma_track.domain.replenishment.errors import (
    ReplenishmentNotFoundError,
    StaleVersionError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
    ReplenishmentRequest,
    StockPolicy,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    bins_in_sites_subquery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox


class SqlAlchemyReplenishmentRequestWriter:
    """Compare-and-set approve/reject; dispatch only from approved."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
    ) -> ReplenishmentRequestSnapshot:
        """function get."""
        row, policy = self._load_locked(tenant_id=tenant_id, request_id=request_id)
        return self._to_snapshot(row, policy)

    def list(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
        site_ids: Collection[UUID] | None = None,
    ) -> PageResult[ReplenishmentRequestSnapshot]:
        """function list."""
        limit = page.clamped_limit()
        statement = (
            select(ReplenishmentRequest, StockPolicy)
            .join(
                StockPolicy,
                (StockPolicy.tenant_id == ReplenishmentRequest.tenant_id)
                & (StockPolicy.id == ReplenishmentRequest.stock_policy_id),
            )
            .where(ReplenishmentRequest.tenant_id == tenant_id)
        )
        if status is not None:
            statement = statement.where(ReplenishmentRequest.status == status)
        if site_ids is not None:
            if not site_ids:
                return PageResult(items=(), next_cursor=None)
            statement = statement.where(
                StockPolicy.bin_id.in_(bins_in_sites_subquery(tenant_id=tenant_id, site_ids=site_ids)),
            )
        if page.cursor is not None:
            statement = statement.where(ReplenishmentRequest.id > self._decode_replenishment_cursor(page.cursor))
        statement = statement.order_by(ReplenishmentRequest.id.asc()).limit(limit + 1)
        rows = list(self._session.execute(statement).all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = None
        if has_more and page_rows:
            last_req, _ = page_rows[-1]
            next_cursor = encode_cursor({"id": str(last_req.id)})
        return PageResult(
            items=tuple(self._to_snapshot(req, policy) for req, policy in page_rows),
            next_cursor=next_cursor,
        )

    @staticmethod
    def _decode_replenishment_cursor(cursor: str) -> UUID:
        """Decode `id` pagination cursor for replenishment requests."""
        try:
            parts = decode_cursor(cursor)
            return UUID(parts["id"])
        except (CursorDecodeError, KeyError, ValueError) as exc:
            raise InvalidCursorError("invalid list cursor") from exc

    def approve(
        self,
        *,
        tenant_id: UUID,
        request: ApproveReplenishmentRequestRequest,
    ) -> ReplenishmentRequestSnapshot:
        """function approve."""
        row, policy = self._load_locked(tenant_id=tenant_id, request_id=request.request_id)
        assert_can_approve(
            current_status=row.status,
            current_version=row.version,
            expected_version=request.expected_version,
        )
        self._cas_decision(
            tenant_id=tenant_id,
            request_id=request.request_id,
            expected_version=request.expected_version,
            new_status=STATUS_APPROVED,
            new_version=next_version_after_decision(current_version=row.version),
            decided_at=request.decided_at,
            decided_by_user_id=request.decided_by_user_id,
        )
        row, policy = self._load_locked(tenant_id=tenant_id, request_id=request.request_id)
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="replenishment.approved",
            aggregate_type="replenishment_request",
            aggregate_id=row.id,
            payload={"request_id": str(row.id), "version": row.version, "status": row.status},
        )
        return self._to_snapshot(row, policy)

    def reject(
        self,
        *,
        tenant_id: UUID,
        request: RejectReplenishmentRequestRequest,
    ) -> ReplenishmentRequestSnapshot:
        """function reject."""
        row, policy = self._load_locked(tenant_id=tenant_id, request_id=request.request_id)
        assert_can_reject(
            current_status=row.status,
            current_version=row.version,
            expected_version=request.expected_version,
        )
        self._cas_decision(
            tenant_id=tenant_id,
            request_id=request.request_id,
            expected_version=request.expected_version,
            new_status=STATUS_REJECTED,
            new_version=next_version_after_decision(current_version=row.version),
            decided_at=request.decided_at,
            decided_by_user_id=request.decided_by_user_id,
        )
        row, policy = self._load_locked(tenant_id=tenant_id, request_id=request.request_id)
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="replenishment.rejected",
            aggregate_type="replenishment_request",
            aggregate_id=row.id,
            payload={"request_id": str(row.id), "version": row.version, "status": row.status},
        )
        return self._to_snapshot(row, policy)

    def dispatch(
        self,
        *,
        tenant_id: UUID,
        request: DispatchReplenishmentRequestRequest,
    ) -> ReplenishmentRequestSnapshot:
        """function dispatch."""
        row, policy = self._load_locked(tenant_id=tenant_id, request_id=request.request_id)
        # Idempotent replay of an already-dispatched request.
        if row.status == STATUS_DISPATCHED:
            return self._to_snapshot(row, policy)
        assert_can_dispatch(current_status=row.status)

        row.status = STATUS_DISPATCHED
        row.version = next_version_after_decision(current_version=row.version)
        row.dispatched_at = request.dispatched_at
        row.dispatched_by_user_id = request.dispatched_by_user_id
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="replenishment.dispatched",
            aggregate_type="replenishment_request",
            aggregate_id=row.id,
            payload={"request_id": str(row.id), "version": row.version, "status": row.status},
        )
        return self._to_snapshot(row, policy)

    def _cas_decision(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
        expected_version: int,
        new_status: str,
        new_version: int,
        decided_at: datetime,
        decided_by_user_id: UUID,
    ) -> None:
        """Compare-and-set draft → decision; raise STALE_VERSION when no row matches."""
        result = self._session.execute(
            update(ReplenishmentRequest)
            .where(
                ReplenishmentRequest.tenant_id == tenant_id,
                ReplenishmentRequest.id == request_id,
                ReplenishmentRequest.version == expected_version,
                ReplenishmentRequest.status == "draft",
            )
            .values(
                status=new_status,
                version=new_version,
                decided_at=decided_at,
                decided_by_user_id=decided_by_user_id,
            )
        )
        updated = int(getattr(result, "rowcount", 0) or 0)
        if updated != 1:
            raise StaleVersionError(
                details={
                    "request_id": str(request_id),
                    "expected_version": expected_version,
                },
            )
        self._session.flush()

    def _load_locked(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
    ) -> tuple[ReplenishmentRequest, StockPolicy]:
        row = self._session.execute(
            select(ReplenishmentRequest)
            .where(
                ReplenishmentRequest.tenant_id == tenant_id,
                ReplenishmentRequest.id == request_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if row is None:
            raise ReplenishmentNotFoundError(
                message="Replenishment request not found",
                details={"request_id": str(request_id)},
            )
        policy = self._session.execute(
            select(StockPolicy).where(
                StockPolicy.tenant_id == tenant_id,
                StockPolicy.id == row.stock_policy_id,
            )
        ).scalar_one()
        return row, policy

    @staticmethod
    def _to_snapshot(
        row: ReplenishmentRequest,
        policy: StockPolicy,
    ) -> ReplenishmentRequestSnapshot:
        return ReplenishmentRequestSnapshot(
            request_id=row.id,
            stock_policy_id=row.stock_policy_id,
            bin_id=policy.bin_id,
            item_id=policy.item_id,
            status=row.status,
            version=row.version,
            suggested_qty=row.suggested_qty,
            quantity_uom=row.quantity_uom,
            decided_at=row.decided_at,
            decided_by_user_id=row.decided_by_user_id,
            dispatched_at=row.dispatched_at,
            dispatched_by_user_id=row.dispatched_by_user_id,
        )
