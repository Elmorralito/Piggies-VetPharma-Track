"""SQLAlchemy adapter for derived per-site/barn feed storage weights and control signals."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.feed_storage import (
    FeedBarnStorageSummary,
    FeedBinItemBalance,
    FeedBinStorageSnapshot,
    FeedControlSignalsResult,
    FeedCountVarianceSignal,
    FeedItemControlSignal,
    FeedOverReceiptSignal,
    FeedSiteStorageSummary,
    FeedStorageSummaryResult,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT
from piggies_vetpharma_track.domain.feed_mill import (
    BIN_STORAGE_GENERAL,
    BIN_STORAGE_HOPPER,
    BIN_STORAGE_SACK_STORAGE,
    FeedWeightProfile,
    HopperItemWeightInput,
    StorageKindWeightBreakdown,
    classify_storage_bucket,
    compute_consume_purchase_ratio,
    compute_cover_days,
    compute_hopper_level,
    compute_over_receipt,
    convert_mass,
    quantize_weight,
    resolve_effective_storage_mode,
    summarize_sack_stock,
    to_base_weight,
)
from piggies_vetpharma_track.domain.feed_mill.errors import FeedMillDomainError
from piggies_vetpharma_track.domain.insights import FactFilter
from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    FeedIngredient,
    InventoryItem,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.counts import (
    InventoryCount,
    InventoryCountLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineReceipt,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import (
    not_reversed,
    tune_read_transaction,
)

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


def _decimal(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _scope_location_filters(scope: FactFilter) -> list[Any]:
    filters: list[Any] = []
    if scope.site_ids is not None:
        filters.append(Site.id.in_(scope.site_ids))
    if scope.barn_ids is not None:
        filters.append(Barn.id.in_(scope.barn_ids))
    return filters


def _breakdown_from_buckets(buckets: dict[str, Decimal]) -> StorageKindWeightBreakdown:
    return StorageKindWeightBreakdown(
        sack_storage_weight=quantize_weight(buckets.get(BIN_STORAGE_SACK_STORAGE, _ZERO)),
        weight_hopper_weight=quantize_weight(buckets.get("weight_hopper", _ZERO)),
        volume_hopper_weight=quantize_weight(buckets.get("volume_hopper", _ZERO)),
        general_weight=quantize_weight(buckets.get(BIN_STORAGE_GENERAL, _ZERO)),
    )


def _to_item_base_qty(
    *,
    quantity: Decimal,
    uom: str,
    base_uom: str,
    sack_weight: Decimal | None,
    bulk_density: Decimal | None,
) -> Decimal:
    if uom.strip() == base_uom.strip():
        return quantize_weight(quantity)
    resolved = to_base_weight(
        quantity=quantity,
        entered_uom=uom,
        profile=FeedWeightProfile(
            base_uom=base_uom,
            sack_weight=sack_weight,
            bulk_density=bulk_density,
        ),
    )
    return resolved.base_quantity


class SqlAlchemyFeedStorageQuery:
    """Read feed storage weights, hopper fills, and control signals from the ledger."""

    def __init__(self, session: Session) -> None:
        self._session = session
        tune_read_transaction(session)

    def _feed_weight_uom(self, *, tenant_id: UUID) -> str:
        uom = self._session.execute(select(Tenant.feed_weight_uom).where(Tenant.id == tenant_id)).scalar_one_or_none()
        return uom or "kg"

    def _load_bin_feed_balances(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        weight_uom: str,
        as_of: datetime | None,
    ) -> dict[UUID, list[tuple[FeedBinItemBalance, HopperItemWeightInput]]]:
        """Return positive feed-item ledger sums per bin."""
        stmt = (
            select(
                InputTransaction.bin_id,
                InventoryItem.id.label("item_id"),
                InventoryItem.code.label("item_code"),
                InventoryItem.name.label("item_name"),
                InventoryItem.base_uom,
                FeedIngredient.sack_weight,
                ReferenceProduct.bulk_density,
                func.sum(InputTransaction.quantity).label("qty_sum"),
            )
            .select_from(InputTransaction)
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == InputTransaction.tenant_id,
                    InventoryItem.id == InputTransaction.item_id,
                ),
            )
            .join(
                Bin,
                and_(Bin.tenant_id == InputTransaction.tenant_id, Bin.id == InputTransaction.bin_id),
            )
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
            .outerjoin(
                FeedIngredient,
                and_(
                    FeedIngredient.tenant_id == InventoryItem.tenant_id,
                    FeedIngredient.id == InventoryItem.id,
                ),
            )
            .outerjoin(
                ReferenceProduct,
                and_(
                    ReferenceProduct.tenant_id == InventoryItem.tenant_id,
                    ReferenceProduct.id == InventoryItem.reference_product_id,
                ),
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                InventoryItem.item_class == ITEM_CLASS_FEED_INGREDIENT,
                *_scope_location_filters(scope),
            )
        )
        if as_of is not None:
            stmt = stmt.where(InputTransaction.occurred_at <= as_of)
        stmt = stmt.group_by(
            InputTransaction.bin_id,
            InventoryItem.id,
            InventoryItem.code,
            InventoryItem.name,
            InventoryItem.base_uom,
            FeedIngredient.sack_weight,
            ReferenceProduct.bulk_density,
        ).having(func.sum(InputTransaction.quantity) > 0)

        per_bin: dict[UUID, list[tuple[FeedBinItemBalance, HopperItemWeightInput]]] = defaultdict(list)
        for row in self._session.execute(stmt).all():
            raw_qty = quantize_weight(_decimal(row.qty_sum))
            tenant_weight = convert_mass(quantity=raw_qty, from_uom=row.base_uom, to_uom=weight_uom)
            sack_wt = _decimal(row.sack_weight) if row.sack_weight is not None else None
            density = _decimal(row.bulk_density) if row.bulk_density is not None else None
            item_balance = FeedBinItemBalance(
                item_id=row.item_id,
                item_code=row.item_code,
                item_name=row.item_name,
                base_uom=row.base_uom,
                weight_in_base_uom=raw_qty,
                weight_in_tenant_uom=tenant_weight,
                sack_weight=sack_wt,
                bulk_density=density,
                sack_count=summarize_sack_stock(weight=raw_qty, sack_weight=sack_wt),
            )
            hopper_in = HopperItemWeightInput(
                item_id=row.item_id,
                weight=raw_qty,
                base_uom=row.base_uom,
                bulk_density=density,
            )
            per_bin[row.bin_id].append((item_balance, hopper_in))
        return per_bin

    def summarize_storage(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        as_of: datetime | None = None,
    ) -> FeedStorageSummaryResult:
        """Return per-site/barn feed weight breakdown and bin/hopper fill state."""
        weight_uom = self._feed_weight_uom(tenant_id=tenant_id)
        per_bin_items = self._load_bin_feed_balances(
            tenant_id=tenant_id,
            scope=scope,
            weight_uom=weight_uom,
            as_of=as_of,
        )
        default_bin_filter = (
            or_(Bin.code != "_DEFAULT", Bin.id.in_(tuple(per_bin_items.keys())))
            if per_bin_items
            else Bin.code != "_DEFAULT"
        )
        rows = self._session.execute(
            select(Site, Barn, Pen, Bin)
            .select_from(Bin)
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
            .where(
                Bin.tenant_id == tenant_id,
                default_bin_filter,
                Bin.is_active.is_(True),
                Bin.deleted_at.is_(None),
                Barn.is_active.is_(True),
                Barn.deleted_at.is_(None),
                Site.is_active.is_(True),
                Site.deleted_at.is_(None),
                *_scope_location_filters(scope),
            )
            .order_by(Site.code, Barn.code, Pen.code, Bin.code)
        ).all()

        sites_meta: dict[UUID, Site] = {}
        barns_by_site: dict[UUID, dict[UUID, Barn]] = defaultdict(dict)
        bins_by_barn: dict[UUID, list[FeedBinStorageSnapshot]] = defaultdict(list)
        barn_buckets: dict[UUID, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
        site_buckets: dict[UUID, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
        tenant_buckets: dict[str, Decimal] = defaultdict(Decimal)

        for site_row, barn_row, pen_row, bin_row in rows:
            sites_meta[site_row.id] = site_row
            barns_by_site[site_row.id][barn_row.id] = barn_row
            item_pairs = per_bin_items.get(bin_row.id, [])
            items = tuple(pair[0] for pair in item_pairs)
            bin_weight = quantize_weight(sum((item.weight_in_tenant_uom for item in items), _ZERO))
            bucket = classify_storage_bucket(storage_kind=bin_row.storage_kind, capacity_uom=bin_row.capacity_uom)
            barn_buckets[barn_row.id][bucket] += bin_weight
            site_buckets[site_row.id][bucket] += bin_weight
            tenant_buckets[bucket] += bin_weight

            hopper_level = None
            if bin_row.storage_kind == BIN_STORAGE_HOPPER:
                hopper_level = compute_hopper_level(
                    items=tuple(pair[1] for pair in item_pairs),
                    capacity=_decimal(bin_row.capacity_quantity) if bin_row.capacity_quantity is not None else None,
                    capacity_uom=bin_row.capacity_uom,
                )
            bins_by_barn[barn_row.id].append(
                FeedBinStorageSnapshot(
                    bin_id=bin_row.id,
                    bin_code=bin_row.code,
                    bin_name=bin_row.name,
                    pen_id=pen_row.id,
                    barn_id=barn_row.id,
                    site_id=site_row.id,
                    storage_kind=bin_row.storage_kind,
                    weight_uom=weight_uom,
                    total_weight=bin_weight,
                    items=items,
                    hopper_level=hopper_level,
                )
            )

        site_summaries: list[FeedSiteStorageSummary] = []
        for site_id, site_row in sites_meta.items():
            barn_summaries: list[FeedBarnStorageSummary] = []
            for barn_id, barn_row in barns_by_site[site_id].items():
                eff_mode, inherited = resolve_effective_storage_mode(
                    site_mode=site_row.feed_storage_mode,
                    barn_mode=barn_row.feed_storage_mode,
                )
                barn_summaries.append(
                    FeedBarnStorageSummary(
                        barn_id=barn_id,
                        barn_code=barn_row.code,
                        barn_name=barn_row.name,
                        site_id=site_id,
                        effective_feed_storage_mode=eff_mode,
                        inherited_mode=inherited,
                        weight_uom=weight_uom,
                        breakdown=_breakdown_from_buckets(barn_buckets[barn_id]),
                        bins=tuple(bins_by_barn[barn_id]),
                    )
                )
            site_summaries.append(
                FeedSiteStorageSummary(
                    site_id=site_id,
                    site_code=site_row.code,
                    site_name=site_row.name,
                    feed_storage_mode=site_row.feed_storage_mode,
                    weight_uom=weight_uom,
                    breakdown=_breakdown_from_buckets(site_buckets[site_id]),
                    barns=tuple(barn_summaries),
                )
            )
        return FeedStorageSummaryResult(
            weight_uom=weight_uom,
            totals=_breakdown_from_buckets(tenant_buckets),
            sites=tuple(site_summaries),
        )

    def _load_item_period_signals(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        weight_uom: str,
        days: int,
        as_of: datetime,
    ) -> tuple[FeedItemControlSignal, ...]:
        since = as_of - timedelta(days=days)
        rows = self._session.execute(
            select(
                Site.id.label("site_id"),
                Site.code.label("site_code"),
                Site.name.label("site_name"),
                InventoryItem.id.label("item_id"),
                InventoryItem.code.label("item_code"),
                InventoryItem.name.label("item_name"),
                InventoryItem.base_uom,
                func.coalesce(
                    func.sum(InputTransaction.quantity).filter(InputTransaction.occurred_at <= as_of),
                    0,
                ).label("on_hand_raw"),
                func.coalesce(
                    func.sum(-InputTransaction.quantity).filter(
                        InputTransaction.movement_type == MOVEMENT_TYPE_CONSUMPTION,
                        InputTransaction.occurred_at >= since,
                        InputTransaction.occurred_at <= as_of,
                        not_reversed(tenant_id),
                    ),
                    0,
                ).label("consumed_raw"),
                func.coalesce(
                    func.sum(InputTransaction.quantity).filter(
                        InputTransaction.movement_type == MOVEMENT_TYPE_RECEIPT,
                        InputTransaction.occurred_at >= since,
                        InputTransaction.occurred_at <= as_of,
                        not_reversed(tenant_id),
                    ),
                    0,
                ).label("received_raw"),
            )
            .select_from(InputTransaction)
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == InputTransaction.tenant_id,
                    InventoryItem.id == InputTransaction.item_id,
                ),
            )
            .join(Bin, and_(Bin.tenant_id == InputTransaction.tenant_id, Bin.id == InputTransaction.bin_id))
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
            .where(
                InputTransaction.tenant_id == tenant_id,
                InventoryItem.item_class == ITEM_CLASS_FEED_INGREDIENT,
                *_scope_location_filters(scope),
            )
            .group_by(
                Site.id,
                Site.code,
                Site.name,
                InventoryItem.id,
                InventoryItem.code,
                InventoryItem.name,
                InventoryItem.base_uom,
            )
            .order_by(Site.code, InventoryItem.code)
        ).all()
        signals: list[FeedItemControlSignal] = []
        for row in rows:
            on_hand = convert_mass(quantity=_decimal(row.on_hand_raw), from_uom=row.base_uom, to_uom=weight_uom)
            consumed = convert_mass(
                quantity=max(_ZERO, _decimal(row.consumed_raw)),
                from_uom=row.base_uom,
                to_uom=weight_uom,
            )
            received = convert_mass(
                quantity=max(_ZERO, _decimal(row.received_raw)),
                from_uom=row.base_uom,
                to_uom=weight_uom,
            )
            avg_daily = quantize_weight(consumed / Decimal(days))
            signals.append(
                FeedItemControlSignal(
                    site_id=row.site_id,
                    site_code=row.site_code,
                    site_name=row.site_name,
                    item_id=row.item_id,
                    item_code=row.item_code,
                    item_name=row.item_name,
                    weight_uom=weight_uom,
                    on_hand_weight=on_hand,
                    consumed_weight=consumed,
                    received_weight=received,
                    consumption_purchase_ratio=compute_consume_purchase_ratio(
                        consumed_weight=consumed,
                        received_weight=received,
                    ),
                    avg_daily_consumed_weight=avg_daily,
                    cover_days=compute_cover_days(
                        on_hand_weight=on_hand,
                        avg_daily_consumed_weight=avg_daily,
                    ),
                )
            )
        return tuple(signals)

    def _load_over_receipts(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        weight_uom: str,
    ) -> tuple[FeedOverReceiptSignal, ...]:
        line_stmt = (
            select(
                PurchaseOrder.id.label("po_id"),
                PurchaseOrder.po_number,
                PurchaseOrderLine.id.label("line_id"),
                PurchaseOrderLine.line_number,
                PurchaseOrderLine.qty_ordered,
                PurchaseOrderLine.qty_uom,
                Site.id.label("site_id"),
                Site.code.label("site_code"),
                Site.name.label("site_name"),
                InventoryItem.id.label("item_id"),
                InventoryItem.code.label("item_code"),
                InventoryItem.name.label("item_name"),
                InventoryItem.base_uom,
                FeedIngredient.sack_weight,
                ReferenceProduct.bulk_density,
            )
            .select_from(PurchaseOrderLine)
            .join(
                PurchaseOrder,
                and_(
                    PurchaseOrder.tenant_id == PurchaseOrderLine.tenant_id,
                    PurchaseOrder.id == PurchaseOrderLine.purchase_order_id,
                ),
            )
            .join(
                Site,
                and_(Site.tenant_id == PurchaseOrder.tenant_id, Site.id == PurchaseOrder.destination_site_id),
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == PurchaseOrderLine.tenant_id,
                    InventoryItem.id == PurchaseOrderLine.item_id,
                ),
            )
            .outerjoin(
                FeedIngredient,
                and_(
                    FeedIngredient.tenant_id == InventoryItem.tenant_id,
                    FeedIngredient.id == InventoryItem.id,
                ),
            )
            .outerjoin(
                ReferenceProduct,
                and_(
                    ReferenceProduct.tenant_id == InventoryItem.tenant_id,
                    ReferenceProduct.id == InventoryItem.reference_product_id,
                ),
            )
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrder.confirmed_at.is_not(None),
                PurchaseOrder.cancelled_at.is_(None),
                PurchaseOrderLine.cancelled_at.is_(None),
                InventoryItem.item_class == ITEM_CLASS_FEED_INGREDIENT,
            )
            .order_by(PurchaseOrder.confirmed_at.desc(), PurchaseOrderLine.line_number.asc())
        )
        if scope.site_ids is not None:
            line_stmt = line_stmt.where(Site.id.in_(scope.site_ids))
        line_rows = self._session.execute(line_stmt).all()
        if not line_rows:
            return ()

        line_ids = [row.line_id for row in line_rows]
        receipt_rows = self._session.execute(
            select(
                PurchaseOrderLineReceipt.purchase_order_line_id,
                PurchaseOrderLineReceipt.quantity,
                PurchaseOrderLineReceipt.qty_uom,
            ).where(
                PurchaseOrderLineReceipt.tenant_id == tenant_id,
                PurchaseOrderLineReceipt.purchase_order_line_id.in_(line_ids),
            )
        ).all()
        receipts_by_line: dict[UUID, list[tuple[Decimal, str]]] = defaultdict(list)
        for rec in receipt_rows:
            receipts_by_line[rec.purchase_order_line_id].append((_decimal(rec.quantity), rec.qty_uom))

        signals: list[FeedOverReceiptSignal] = []
        for row in line_rows:
            sack_wt = _decimal(row.sack_weight) if row.sack_weight is not None else None
            density = _decimal(row.bulk_density) if row.bulk_density is not None else None
            try:
                ordered_base = _to_item_base_qty(
                    quantity=_decimal(row.qty_ordered),
                    uom=row.qty_uom,
                    base_uom=row.base_uom,
                    sack_weight=sack_wt,
                    bulk_density=density,
                )
                received_base = sum(
                    (
                        _to_item_base_qty(
                            quantity=qty,
                            uom=uom,
                            base_uom=row.base_uom,
                            sack_weight=sack_wt,
                            bulk_density=density,
                        )
                        for qty, uom in receipts_by_line.get(row.line_id, [])
                    ),
                    _ZERO,
                )
                metrics = compute_over_receipt(
                    ordered_qty=ordered_base,
                    received_qty=received_base,
                    item_base_uom=row.base_uom,
                    target_weight_uom=weight_uom,
                    sack_weight=sack_wt,
                )
            except FeedMillDomainError:
                continue
            if metrics.over_receipt_weight <= _ZERO:
                continue
            signals.append(
                FeedOverReceiptSignal(
                    purchase_order_id=row.po_id,
                    po_number=row.po_number,
                    line_id=row.line_id,
                    line_number=row.line_number,
                    site_id=row.site_id,
                    site_code=row.site_code,
                    site_name=row.site_name,
                    item_id=row.item_id,
                    item_code=row.item_code,
                    item_name=row.item_name,
                    weight_uom=weight_uom,
                    metrics=metrics,
                )
            )
        return tuple(signals)

    def _load_count_variances(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        weight_uom: str,
        days: int,
        as_of: datetime,
    ) -> tuple[FeedCountVarianceSignal, ...]:
        since = as_of - timedelta(days=days)
        rows = self._session.execute(
            select(
                InventoryCount.id.label("count_id"),
                InventoryCount.closed_at,
                Site.id.label("site_id"),
                Barn.id.label("barn_id"),
                Bin.id.label("bin_id"),
                Bin.code.label("bin_code"),
                InventoryItem.id.label("item_id"),
                InventoryItem.code.label("item_code"),
                InventoryItem.name.label("item_name"),
                InventoryItem.base_uom,
                InventoryCountLine.expected_qty,
                InventoryCountLine.counted_qty,
            )
            .select_from(InventoryCountLine)
            .join(
                InventoryCount,
                and_(
                    InventoryCount.tenant_id == InventoryCountLine.tenant_id,
                    InventoryCount.id == InventoryCountLine.count_id,
                ),
            )
            .join(Bin, and_(Bin.tenant_id == InventoryCount.tenant_id, Bin.id == InventoryCount.bin_id))
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == InventoryCountLine.tenant_id,
                    InventoryItem.id == InventoryCountLine.item_id,
                ),
            )
            .where(
                InventoryCountLine.tenant_id == tenant_id,
                InventoryCount.status == "closed",
                InventoryCount.closed_at >= since,
                InventoryCount.closed_at <= as_of,
                InventoryCountLine.expected_qty.is_not(None),
                InventoryItem.item_class == ITEM_CLASS_FEED_INGREDIENT,
                *_scope_location_filters(scope),
            )
            .order_by(InventoryCount.closed_at.desc(), Bin.code, InventoryItem.code)
        ).all()

        variances: list[FeedCountVarianceSignal] = []
        for row in rows:
            expected_w = convert_mass(
                quantity=_decimal(row.expected_qty),
                from_uom=row.base_uom,
                to_uom=weight_uom,
            )
            counted_w = convert_mass(
                quantity=_decimal(row.counted_qty),
                from_uom=row.base_uom,
                to_uom=weight_uom,
            )
            delta_w = quantize_weight(counted_w - expected_w)
            variance_pct = quantize_weight((delta_w / expected_w) * _HUNDRED) if expected_w > _ZERO else None
            variances.append(
                FeedCountVarianceSignal(
                    count_id=row.count_id,
                    closed_at=row.closed_at,
                    site_id=row.site_id,
                    barn_id=row.barn_id,
                    bin_id=row.bin_id,
                    bin_code=row.bin_code,
                    item_id=row.item_id,
                    item_code=row.item_code,
                    item_name=row.item_name,
                    weight_uom=weight_uom,
                    expected_weight=expected_w,
                    counted_weight=counted_w,
                    variance_weight=delta_w,
                    variance_pct=variance_pct,
                )
            )
        return tuple(variances)

    def control_signals(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        days: int = 30,
        as_of: datetime | None = None,
    ) -> FeedControlSignalsResult:
        """Return ratio, cover days, over-receipts (sacks + weight), and count variances."""
        now = as_of or datetime.now(tz=UTC)
        weight_uom = self._feed_weight_uom(tenant_id=tenant_id)
        return FeedControlSignalsResult(
            weight_uom=weight_uom,
            window_days=days,
            item_signals=self._load_item_period_signals(
                tenant_id=tenant_id,
                scope=scope,
                weight_uom=weight_uom,
                days=days,
                as_of=now,
            ),
            over_receipts=self._load_over_receipts(
                tenant_id=tenant_id,
                scope=scope,
                weight_uom=weight_uom,
            ),
            count_variances=self._load_count_variances(
                tenant_id=tenant_id,
                scope=scope,
                weight_uom=weight_uom,
                days=days,
                as_of=now,
            ),
        )
