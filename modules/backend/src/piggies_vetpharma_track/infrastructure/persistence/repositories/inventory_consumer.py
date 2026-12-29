"""SQLAlchemy adapter: FEFO consume with VFD gate and dose lock (FR-4.2 / FR-8.x)."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.inventory_consumer import (
    ConsumeInventoryLeg,
    ConsumeInventoryRequest,
    ConsumeInventoryResult,
    DoseLimitApproachingEvent,
)
from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.domain.compliance import (
    VfdAuthorizationRequiredError,
    VfdNotApplicableError,
    VfdSnapshot,
    assert_dose_uom_matches,
    assert_dose_within_limit,
    assert_vfd_applicable_at,
    is_dose_approaching_limit,
    net_consumed_dose,
)
from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_CONSUMPTION,
    assert_signed_quantity_for_movement,
)
from piggies_vetpharma_track.domain.lots import (
    FefoAllocation,
    LotAvailability,
    allocate_fefo,
    allocate_single_lot,
)
from piggies_vetpharma_track.infrastructure.observability.metric_names import METRIC_DOSE_WARNING
from piggies_vetpharma_track.infrastructure.observability.metrics import get_platform_metrics
from piggies_vetpharma_track.infrastructure.persistence.lot_locks import (
    lock_inventory_lots_fefo,
    lot_ledger_balances,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    InventoryItem,
    MedicalProduct,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import AnimalGroup, Vfd
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen
from piggies_vetpharma_track.infrastructure.persistence.models.platform import DoseLimitAlert
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import (
    SqlAlchemyOutboxWriter,
)


@dataclass(frozen=True, slots=True)
class _VfdGate:
    """A locked, validated VFD plus the dose already consumed under it."""

    vfd: Vfd
    already_consumed: Decimal


class SqlAlchemyInventoryConsumer:
    """Lock VFD (when required) + lots, allocate FEFO, append consumption rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def consume(
        self,
        *,
        tenant_id: UUID,
        request: ConsumeInventoryRequest,
    ) -> ConsumeInventoryResult:
        """Validate authorization before any ledger write; caller commits."""
        if request.quantity <= 0:
            raise ValueError("consumption quantity must be positive")

        gate = self._authorize_vfd(tenant_id=tenant_id, request=request)
        lots = self.lock_lot_availability(tenant_id=tenant_id, request=request)
        if request.lot_id is not None:
            allocations = allocate_single_lot(
                lots=lots,
                lot_id=request.lot_id,
                quantity_needed=request.quantity,
            )
        else:
            allocations = allocate_fefo(
                lots=lots,
                quantity_needed=request.quantity,
            )
        legs = self._append_consumption_legs(
            tenant_id=tenant_id,
            request=request,
            allocations=allocations,
            gate=gate,
        )

        dose_warning: DoseLimitApproachingEvent | None = None
        if gate is not None:
            # Savepoint: alert failure must not roll back the ledger write (FR-8.4).
            nested = self._session.begin_nested()
            try:
                dose_warning = self._maybe_emit_dose_warning(
                    tenant_id=tenant_id,
                    vfd=gate.vfd,
                    consumed=gate.already_consumed + request.quantity,
                    threshold_ratio=request.dose_warning_threshold_ratio,
                    correlation_id=request.correlation_id or uuid.uuid4(),
                )
                nested.commit()
            except Exception:
                nested.rollback()
                dose_warning = None

        aggregate_id = legs[0].input_transaction_id if legs else uuid.uuid4()
        SqlAlchemyOutboxWriter(self._session).append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type="inventory.consumed",
                aggregate_type="input_transaction",
                aggregate_id=aggregate_id,
                correlation_id=request.correlation_id,
                payload={
                    "item_id": str(request.item_id),
                    "bin_id": str(request.bin_id),
                    "quantity": str(request.quantity),
                    "quantity_uom": request.quantity_uom,
                    "leg_transaction_ids": [str(leg.input_transaction_id) for leg in legs],
                    "vfd_id": str(gate.vfd.id) if gate is not None else None,
                },
            ),
        )
        self._session.flush()
        return ConsumeInventoryResult(
            legs=legs,
            vfd_id=gate.vfd.id if gate is not None else None,
            dose_warning=dose_warning,
        )

    def lock_lot_availability(
        self,
        *,
        tenant_id: UUID,
        request: ConsumeInventoryRequest,
    ) -> list[LotAvailability]:
        """Lock the bin's lots in FEFO order, then derive each balance from the ledger.

        Public for NFR-2.2 latency probes — row locks are never dropped.
        """
        started = time.perf_counter()
        locked_lots = lock_inventory_lots_fefo(
            self._session,
            tenant_id=tenant_id,
            item_id=request.item_id,
            bin_id=request.bin_id,
        )
        balances = lot_ledger_balances(
            self._session,
            tenant_id=tenant_id,
            item_id=request.item_id,
            bin_id=request.bin_id,
            lot_ids=[lot.id for lot in locked_lots],
        )

        duration_ms = (time.perf_counter() - started) * 1000.0
        get_platform_metrics().observe_duration(
            name="fefo_selection_duration_seconds",
            seconds=duration_ms / 1000.0,
        )

        return [
            LotAvailability(
                lot_id=lot.id,
                quantity_on_hand=balances.get(lot.id, Decimal("0")),
                expiry_date=lot.expiry_date,
                received_at=lot.received_at,
            )
            for lot in locked_lots
        ]

    def _append_consumption_legs(
        self,
        *,
        tenant_id: UUID,
        request: ConsumeInventoryRequest,
        allocations: list[FefoAllocation],
        gate: _VfdGate | None,
    ) -> tuple[ConsumeInventoryLeg, ...]:
        """Append one negative ledger row per allocated lot, carrying VFD evidence."""
        legs: list[ConsumeInventoryLeg] = []
        for allocation in allocations:
            signed_qty = -allocation.quantity
            assert_signed_quantity_for_movement(
                movement_type=MOVEMENT_TYPE_CONSUMPTION,
                quantity=signed_qty,
            )
            entered_qty: Decimal | None = None
            entered_uom: str | None = None
            conversion_factor: Decimal | None = None
            if request.entered_quantity is not None and request.entered_uom is not None and request.conversion_factor:
                entered_uom = request.entered_uom
                conversion_factor = request.conversion_factor
                if len(allocations) == 1:
                    entered_qty = -request.entered_quantity
                else:
                    entered_qty = -(allocation.quantity / request.conversion_factor).quantize(
                        Decimal("0.000001"),
                        rounding=ROUND_HALF_EVEN,
                    )
            txn_id = uuid.uuid4()
            self._session.add(
                InputTransaction(
                    tenant_id=tenant_id,
                    id=txn_id,
                    item_id=request.item_id,
                    bin_id=request.bin_id,
                    lot_id=allocation.lot_id,
                    movement_type=MOVEMENT_TYPE_CONSUMPTION,
                    quantity=signed_qty,
                    quantity_uom=request.quantity_uom,
                    entered_quantity=entered_qty,
                    entered_uom=entered_uom,
                    conversion_factor=conversion_factor,
                    occurred_at=request.occurred_at,
                    actor_user_id=request.actor_user_id,
                    vfd_id=gate.vfd.id if gate is not None else None,
                    vfd_version=gate.vfd.version if gate is not None else None,
                    animal_group_id=gate.vfd.animal_group_id if gate is not None else None,
                )
            )
            legs.append(
                ConsumeInventoryLeg(
                    lot_id=allocation.lot_id,
                    input_transaction_id=txn_id,
                    quantity=signed_qty,
                )
            )
        return tuple(legs)

    def _authorize_vfd(
        self,
        *,
        tenant_id: UUID,
        request: ConsumeInventoryRequest,
    ) -> _VfdGate | None:
        """Lock and validate the VFD for VFD-controlled items (FR-8.1 / FR-8.2).

        Returns ``None`` for products that do not require a VFD. The row lock is
        what makes the dose-headroom check safe against concurrent consumption.
        """
        # Medical products store the flag on the subtype; supervised supplies
        # store it on the reference product (no medical_product row).
        requires_vfd = self._session.execute(
            select(func.coalesce(MedicalProduct.requires_vfd, ReferenceProduct.requires_vfd))
            .select_from(InventoryItem)
            .outerjoin(
                MedicalProduct,
                and_(
                    MedicalProduct.tenant_id == InventoryItem.tenant_id,
                    MedicalProduct.id == InventoryItem.id,
                ),
            )
            .join(
                ReferenceProduct,
                and_(
                    ReferenceProduct.tenant_id == InventoryItem.tenant_id,
                    ReferenceProduct.id == InventoryItem.reference_product_id,
                ),
            )
            .where(
                InventoryItem.tenant_id == tenant_id,
                InventoryItem.id == request.item_id,
            )
        ).scalar_one_or_none()
        if not requires_vfd:
            return None

        if request.vfd_id is None:
            raise VfdAuthorizationRequiredError(
                "VFD-controlled consumption requires an explicit vfd_id",
                details={"item_id": str(request.item_id)},
            )
        if request.actor_user_id is None:
            raise VfdAuthorizationRequiredError(
                "VFD-controlled consumption requires an actor_user_id for evidence",
                details={"item_id": str(request.item_id)},
            )

        locked_vfd = (
            self._session.execute(
                select(Vfd).where(Vfd.tenant_id == tenant_id, Vfd.id == request.vfd_id).with_for_update()
            )
            .scalars()
            .one_or_none()
        )
        if locked_vfd is None:
            raise VfdNotApplicableError(
                "VFD not found for tenant",
                details={"vfd_id": str(request.vfd_id)},
            )

        animal_group = self._session.get(AnimalGroup, (tenant_id, locked_vfd.animal_group_id))
        if animal_group is None:
            raise VfdNotApplicableError(
                "VFD animal group not found for tenant",
                details={"vfd_id": str(locked_vfd.id), "animal_group_id": str(locked_vfd.animal_group_id)},
            )

        bin_site_id = self._session.execute(
            select(Barn.site_id)
            .select_from(Bin)
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .where(Bin.tenant_id == tenant_id, Bin.id == request.bin_id)
        ).scalar_one_or_none()
        if bin_site_id is None:
            raise VfdNotApplicableError(
                "Consumption bin site could not be resolved",
                details={"bin_id": str(request.bin_id)},
            )

        assert_vfd_applicable_at(
            vfd=VfdSnapshot(
                vfd_id=locked_vfd.id,
                item_id=locked_vfd.item_id,
                animal_group_id=locked_vfd.animal_group_id,
                version=locked_vfd.version,
                valid_from=locked_vfd.valid_from,
                valid_to=locked_vfd.valid_to,
                revoked_at=locked_vfd.revoked_at,
                animal_group_site_id=animal_group.site_id,
                animal_group_is_active=animal_group.is_active,
            ),
            item_id=request.item_id,
            occurred_at=request.occurred_at,
            bin_site_id=bin_site_id,
            evaluated_at=datetime.now(UTC),
        )
        assert_dose_uom_matches(
            request_uom=request.quantity_uom,
            vfd_dose_uom=locked_vfd.dose_uom,
        )

        qty_total = self._session.execute(
            select(func.coalesce(func.sum(InputTransaction.quantity), 0)).where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.vfd_id == locked_vfd.id,
            )
        ).scalar_one()
        already = net_consumed_dose(
            signed_ledger_quantities=[Decimal(str(qty_total))],
        )
        assert_dose_within_limit(
            already_consumed=already,
            requested=request.quantity,
            dose_limit=Decimal(str(locked_vfd.dose_limit)),
        )
        return _VfdGate(vfd=locked_vfd, already_consumed=already)

    def _maybe_emit_dose_warning(
        self,
        *,
        tenant_id: UUID,
        vfd: Vfd,
        consumed: Decimal,
        threshold_ratio: Decimal,
        correlation_id: UUID,
    ) -> DoseLimitApproachingEvent | None:
        """Insert one alert per (tenant, vfd, threshold); repeats return ``None``."""
        if not is_dose_approaching_limit(
            consumed=consumed,
            dose_limit=Decimal(str(vfd.dose_limit)),
            threshold_ratio=threshold_ratio,
        ):
            return None
        threshold_bps = int(threshold_ratio * 10000)
        alert_id = uuid.uuid4()
        emitted_at = datetime.now(tz=UTC)
        stmt = (
            insert(DoseLimitAlert)
            .values(
                tenant_id=tenant_id,
                id=alert_id,
                vfd_id=vfd.id,
                threshold_ratio_bps=threshold_bps,
                consumed_dose=consumed,
                dose_limit=vfd.dose_limit,
                correlation_id=correlation_id,
                emitted_at=emitted_at,
            )
            .on_conflict_do_nothing(
                constraint="uq_dose_limit_alert_tenant_vfd_threshold",
            )
            .returning(DoseLimitAlert.id)
        )
        inserted_id = self._session.execute(stmt).scalar_one_or_none()
        if inserted_id is None:
            return None
        get_platform_metrics().increment(name=METRIC_DOSE_WARNING)
        return DoseLimitApproachingEvent(
            alert_id=inserted_id,
            vfd_id=vfd.id,
            consumed_dose=consumed,
            dose_limit=Decimal(str(vfd.dose_limit)),
            threshold_ratio_bps=threshold_bps,
            correlation_id=correlation_id,
        )
