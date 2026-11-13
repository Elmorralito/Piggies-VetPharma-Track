"""SQLAlchemy adapter: near-expiry lot scan with dedupe (FR-4.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.lot_expiry_scanner import (
    LotExpiryAlertEvent,
    ScanLotsNearingExpiryRequest,
    ScanLotsNearingExpiryResult,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT
from piggies_vetpharma_track.domain.lots import is_nearing_expiry
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.models.platform import (
    JOB_STATUS_FAILED,
    JOB_STATUS_SUCCEEDED,
    LotExpiryAlert,
    ScheduledJobRun,
)

JOB_NAME_LOT_EXPIRY_SCAN = "lot_expiry_scan"


class SqlAlchemyLotExpiryScanner:
    """Emit at most one alert per (tenant, lot, within_days); record job outcome.

    Only lots with positive derived on-hand qualify. Failures are recorded via
    ``record_failure`` after the caller's Unit of Work rolls back scan work.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def scan(
        self,
        *,
        tenant_id: UUID,
        request: ScanLotsNearingExpiryRequest,
    ) -> ScanLotsNearingExpiryResult:
        """function scan."""
        horizon = request.as_of + timedelta(days=request.within_days)
        on_hand = (
            select(
                InputTransaction.lot_id.label("lot_id"),
                func.sum(InputTransaction.quantity).label("qty"),
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.lot_id.is_not(None),
            )
            .group_by(InputTransaction.lot_id)
            .having(func.sum(InputTransaction.quantity) > 0)
            .subquery()
        )
        lot_filter = [
            InventoryLot.tenant_id == tenant_id,
            InventoryLot.expiry_date.is_not(None),
            InventoryLot.expiry_date >= request.as_of,
            InventoryLot.expiry_date <= horizon,
        ]
        if not request.include_feed:
            lot_filter.append(InventoryItem.item_class != ITEM_CLASS_FEED_INGREDIENT)
        candidates = (
            self._session.execute(
                select(InventoryLot)
                .join(on_hand, on_hand.c.lot_id == InventoryLot.id)
                .join(
                    InventoryItem,
                    and_(
                        InventoryItem.tenant_id == InventoryLot.tenant_id,
                        InventoryItem.id == InventoryLot.item_id,
                    ),
                )
                .where(*lot_filter)
                .order_by(InventoryLot.expiry_date.asc(), InventoryLot.id.asc())
            )
            .scalars()
            .all()
        )

        emitted: list[LotExpiryAlertEvent] = []
        skipped = 0
        finished_at = datetime.now(tz=UTC)

        for lot in candidates:
            assert lot.expiry_date is not None
            if not is_nearing_expiry(
                expiry_date=lot.expiry_date,
                as_of=request.as_of,
                within_days=request.within_days,
            ):
                continue

            alert_id = uuid.uuid4()
            stmt = (
                insert(LotExpiryAlert)
                .values(
                    tenant_id=tenant_id,
                    id=alert_id,
                    lot_id=lot.id,
                    item_id=lot.item_id,
                    bin_id=lot.bin_id,
                    expiry_date=lot.expiry_date,
                    within_days=request.within_days,
                    as_of_date=request.as_of,
                    emitted_at=finished_at,
                )
                .on_conflict_do_nothing(
                    constraint="uq_lot_expiry_alert_tenant_lot_within_days",
                )
                .returning(LotExpiryAlert.id)
            )
            inserted_id = self._session.execute(stmt).scalar_one_or_none()
            if inserted_id is None:
                skipped += 1
                continue
            emitted.append(
                LotExpiryAlertEvent(
                    lot_id=lot.id,
                    item_id=lot.item_id,
                    bin_id=lot.bin_id,
                    expiry_date=lot.expiry_date,
                    alert_id=inserted_id,
                )
            )

        job_run_id = uuid.uuid4()
        self._session.add(
            ScheduledJobRun(
                tenant_id=tenant_id,
                id=job_run_id,
                job_name=JOB_NAME_LOT_EXPIRY_SCAN,
                status=JOB_STATUS_SUCCEEDED,
                started_at=request.started_at,
                finished_at=finished_at,
                alerts_emitted=len(emitted),
                alerts_skipped=skipped,
            )
        )
        self._session.flush()
        return ScanLotsNearingExpiryResult(
            job_run_id=job_run_id,
            alerts_emitted=tuple(emitted),
            alerts_skipped_duplicate=skipped,
            status=JOB_STATUS_SUCCEEDED,
        )

    def record_failure(
        self,
        *,
        tenant_id: UUID,
        started_at: datetime,
        error_message: str,
    ) -> UUID:
        """Persist a failed job outcome after the scan transaction rolled back."""
        finished_at = datetime.now(tz=UTC)
        job_run_id = uuid.uuid4()
        self._session.add(
            ScheduledJobRun(
                tenant_id=tenant_id,
                id=job_run_id,
                job_name=JOB_NAME_LOT_EXPIRY_SCAN,
                status=JOB_STATUS_FAILED,
                started_at=started_at,
                finished_at=finished_at,
                alerts_emitted=0,
                alerts_skipped=0,
                error_message=error_message[:2000],
            )
        )
        self._session.flush()
        return job_run_id
