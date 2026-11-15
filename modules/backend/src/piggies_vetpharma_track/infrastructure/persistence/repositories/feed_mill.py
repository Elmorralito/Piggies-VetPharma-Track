"""SQLAlchemy adapter: feed rations and mill batches (FR-2.5 / FR-2.6)."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.feed_mill import (
    CreateFeedBatchRequest,
    CreateRationRequest,
    FeedBatchSnapshot,
    RationDetail,
    RationLineSnapshot,
    RationSummary,
)
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.domain.feed_mill.errors import (
    DuplicateFeedBatchLotCodeError,
    DuplicateRationVersionError,
    RationNotFoundError,
)
from piggies_vetpharma_track.domain.feed_mill.ration import assert_inclusion_total
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.infrastructure.persistence.models.feed_mill import (
    FeedBatch,
    Ration,
    RationLine,
)


def _ration_summary(row: Ration) -> RationSummary:
    lines = tuple(
        RationLineSnapshot(
            line_id=line.id,
            item_id=line.item_id,
            pct_inclusion=line.pct_inclusion,
        )
        for line in sorted(row.lines, key=lambda item: str(item.item_id))
    )
    return RationSummary(
        id=row.id,
        name=row.name,
        version=row.version,
        target_stage=row.target_stage,
        lines=lines,
    )


def _ration_detail(row: Ration) -> RationDetail:
    lines = tuple(
        RationLineSnapshot(
            line_id=line.id,
            item_id=line.item_id,
            pct_inclusion=line.pct_inclusion,
        )
        for line in sorted(row.lines, key=lambda item: str(item.item_id))
    )
    return RationDetail(
        id=row.id,
        name=row.name,
        version=row.version,
        target_stage=row.target_stage,
        lines=lines,
    )


def _batch_snapshot(row: FeedBatch) -> FeedBatchSnapshot:
    return FeedBatchSnapshot(
        id=row.id,
        ration_id=row.ration_id,
        lot_code=row.lot_code,
        quantity=row.quantity,
        quantity_uom=row.quantity_uom,
        produced_at=row.produced_at,
    )


class SqlAlchemyFeedMillRepository:
    """Tenant-scoped ration and feed-batch persistence."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_rations(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[RationSummary]:
        """function list_rations."""
        limit = page.clamped_limit()
        statement = select(Ration).where(Ration.tenant_id == tenant_id).options(selectinload(Ration.lines))
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_name = parts["name"]
                cursor_version = int(parts["version"])
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    Ration.name > cursor_name,
                    and_(Ration.name == cursor_name, Ration.version > cursor_version),
                    and_(
                        Ration.name == cursor_name,
                        Ration.version == cursor_version,
                        Ration.id > cursor_id,
                    ),
                )
            )
        statement = statement.order_by(
            Ration.name.asc(),
            Ration.version.asc(),
            Ration.id.asc(),
        ).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = tuple(_ration_summary(row) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor(
                {
                    "name": last.name,
                    "version": str(last.version),
                    "id": str(last.id),
                }
            )
        return PageResult(items=items, next_cursor=next_cursor)

    def get_ration(self, *, tenant_id: UUID, ration_id: UUID) -> RationDetail:
        """function get_ration."""
        row = self._load_ration(tenant_id=tenant_id, ration_id=ration_id)
        if row is None:
            raise RationNotFoundError()
        return _ration_detail(row)

    def create_ration(
        self,
        *,
        tenant_id: UUID,
        request: CreateRationRequest,
    ) -> RationDetail:
        """function create_ration."""
        assert_inclusion_total(line.pct_inclusion for line in request.lines)
        ration_id = uuid.uuid4()
        ration = Ration(
            tenant_id=tenant_id,
            id=ration_id,
            name=request.name.strip(),
            version=request.version,
            target_stage=request.target_stage.strip(),
        )
        self._session.add(ration)
        for line in request.lines:
            self._session.add(
                RationLine(
                    tenant_id=tenant_id,
                    id=uuid.uuid4(),
                    ration_id=ration_id,
                    item_id=line.item_id,
                    pct_inclusion=line.pct_inclusion,
                )
            )
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateRationVersionError(details={"name": request.name, "version": str(request.version)}) from exc
        loaded = self._load_ration(tenant_id=tenant_id, ration_id=ration_id)
        assert loaded is not None
        return _ration_detail(loaded)

    def list_batches(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[FeedBatchSnapshot]:
        """function list_batches."""
        limit = page.clamped_limit()
        statement = select(FeedBatch).where(FeedBatch.tenant_id == tenant_id)
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_lot = parts["lot_code"]
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    FeedBatch.lot_code > cursor_lot,
                    and_(FeedBatch.lot_code == cursor_lot, FeedBatch.id > cursor_id),
                )
            )
        statement = statement.order_by(FeedBatch.lot_code.asc(), FeedBatch.id.asc()).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = tuple(_batch_snapshot(row) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"lot_code": last.lot_code, "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)

    def create_batch(
        self,
        *,
        tenant_id: UUID,
        request: CreateFeedBatchRequest,
    ) -> FeedBatchSnapshot:
        """function create_batch."""
        ration = self._session.execute(
            select(Ration.id).where(
                Ration.tenant_id == tenant_id,
                Ration.id == request.ration_id,
            )
        ).scalar_one_or_none()
        if ration is None:
            raise RationNotFoundError()
        row = FeedBatch(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            ration_id=request.ration_id,
            lot_code=request.lot_code.strip(),
            quantity=request.quantity,
            quantity_uom=request.quantity_uom.strip(),
            produced_at=request.produced_at,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateFeedBatchLotCodeError(details={"lot_code": request.lot_code}) from exc
        return _batch_snapshot(row)

    def _load_ration(self, *, tenant_id: UUID, ration_id: UUID) -> Ration | None:
        return self._session.execute(
            select(Ration)
            .where(Ration.tenant_id == tenant_id, Ration.id == ration_id)
            .options(selectinload(Ration.lines))
        ).scalar_one_or_none()
