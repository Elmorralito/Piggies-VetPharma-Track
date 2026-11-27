"""SQLAlchemy adapter: stock-policy upsert with derived reorder point (FR-7.1)."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.stock_policy import (
    StockPolicySnapshot,
    UpsertStockPolicyRequest,
)
from piggies_vetpharma_track.domain.replenishment import (
    assert_valid_policy_inputs,
    derive_reorder_point,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.location import Bin
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import StockPolicy
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    bins_in_sites_subquery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox


class SqlAlchemyStockPolicyWriter:
    """Persist demand / lead-time / safety-stock inputs; never store reorder point."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(
        self,
        *,
        tenant_id: UUID,
        request: UpsertStockPolicyRequest,
    ) -> StockPolicySnapshot:
        """function upsert."""
        assert_valid_policy_inputs(
            average_daily_demand=request.average_daily_demand,
            lead_time_days=request.lead_time_days,
            safety_stock=request.safety_stock,
            quantity_uom=request.quantity_uom,
        )
        self._require_item(tenant_id=tenant_id, item_id=request.item_id)
        self._require_bin(tenant_id=tenant_id, bin_id=request.bin_id)

        policy_id = uuid.uuid4()
        quantity_uom = request.quantity_uom.strip()
        stmt = (
            insert(StockPolicy)
            .values(
                tenant_id=tenant_id,
                id=policy_id,
                item_id=request.item_id,
                bin_id=request.bin_id,
                average_daily_demand=request.average_daily_demand,
                lead_time_days=request.lead_time_days,
                safety_stock=request.safety_stock,
                quantity_uom=quantity_uom,
                is_active=request.is_active,
            )
            .on_conflict_do_update(
                constraint="uq_stock_policy_tenant_item_bin",
                set_={
                    "average_daily_demand": request.average_daily_demand,
                    "lead_time_days": request.lead_time_days,
                    "safety_stock": request.safety_stock,
                    "quantity_uom": quantity_uom,
                    "is_active": request.is_active,
                },
            )
            .returning(StockPolicy.id)
        )
        upserted_id = self._session.execute(stmt).scalar_one()
        policy = self._session.execute(
            select(StockPolicy).where(
                StockPolicy.tenant_id == tenant_id,
                StockPolicy.id == upserted_id,
            )
        ).scalar_one()
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="stock_policy.upserted",
            aggregate_type="stock_policy",
            aggregate_id=policy.id,
            payload={
                "policy_id": str(policy.id),
                "item_id": str(policy.item_id),
                "bin_id": str(policy.bin_id),
                "is_active": policy.is_active,
            },
        )
        return self._to_snapshot(policy)

    def list(
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID | None = None,
        item_id: UUID | None = None,
        site_ids: Collection[UUID] | None = None,
    ) -> tuple[StockPolicySnapshot, ...]:
        """function list."""
        statement = select(StockPolicy).where(StockPolicy.tenant_id == tenant_id)
        if bin_id is not None:
            statement = statement.where(StockPolicy.bin_id == bin_id)
        if item_id is not None:
            statement = statement.where(StockPolicy.item_id == item_id)
        if site_ids is not None:
            allowed_sites = tuple(dict.fromkeys(site_ids))
            if not allowed_sites:
                return ()
            allowed_bins = bins_in_sites_subquery(tenant_id=tenant_id, site_ids=allowed_sites)
            statement = statement.where(StockPolicy.bin_id.in_(allowed_bins))
        statement = statement.order_by(StockPolicy.id.asc())
        rows = self._session.execute(statement).scalars().all()
        return tuple(self._to_snapshot(row) for row in rows)

    def _require_item(self, *, tenant_id: UUID, item_id: UUID) -> None:
        exists = self._session.execute(
            select(InventoryItem.id).where(
                InventoryItem.tenant_id == tenant_id,
                InventoryItem.id == item_id,
            )
        ).scalar_one_or_none()
        if exists is None:
            from piggies_vetpharma_track.domain.replenishment import ReplenishmentNotFoundError

            raise ReplenishmentNotFoundError(
                message="Inventory item not found",
                details={"item_id": str(item_id)},
            )

    def _require_bin(self, *, tenant_id: UUID, bin_id: UUID) -> None:
        exists = self._session.execute(
            select(Bin.id).where(Bin.tenant_id == tenant_id, Bin.id == bin_id)
        ).scalar_one_or_none()
        if exists is None:
            from piggies_vetpharma_track.domain.replenishment import ReplenishmentNotFoundError

            raise ReplenishmentNotFoundError(
                message="Bin not found",
                details={"bin_id": str(bin_id)},
            )

    @staticmethod
    def _to_snapshot(policy: StockPolicy) -> StockPolicySnapshot:
        reorder_point = derive_reorder_point(
            average_daily_demand=policy.average_daily_demand,
            lead_time_days=policy.lead_time_days,
            safety_stock=policy.safety_stock,
        )
        return StockPolicySnapshot(
            policy_id=policy.id,
            item_id=policy.item_id,
            bin_id=policy.bin_id,
            average_daily_demand=policy.average_daily_demand,
            lead_time_days=policy.lead_time_days,
            safety_stock=policy.safety_stock,
            quantity_uom=policy.quantity_uom,
            is_active=policy.is_active,
            reorder_point=reorder_point,
        )
