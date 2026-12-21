"""SQLAlchemy repository for receipt AI-assist thumbs feedback."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.receipt_ai_assist_feedback import (
    ReceiptAiAssistFeedbackRecord,
    UpdateDetachedReceiptAiAssistFeedback,
    UpsertReceiptAiAssistFeedback,
)
from piggies_vetpharma_track.domain.platform.cursor import CursorDecodeError, decode_cursor, encode_cursor
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptAiAssistFeedback,
)


def _to_record(row: ReceiptAiAssistFeedback) -> ReceiptAiAssistFeedbackRecord:
    return ReceiptAiAssistFeedbackRecord(
        id=row.id,
        receipt_import_id=row.receipt_import_id,
        source_receipt_import_id=row.source_receipt_import_id,
        line_index=row.line_index,
        page_number=row.page_number,
        raw_text=row.raw_text,
        kind_shown=row.kind_shown,
        vote=row.vote,
        reason=row.reason,
        assist_source=row.assist_source,
        parser_miss=row.parser_miss,
        created_by_user_id=row.created_by_user_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        chosen_catalog_name=row.chosen_catalog_name,
    )


class SqlAlchemyReceiptAiAssistFeedbackRepository:
    """Persist AI-assist thumbs feedback through the ORM."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert_for_line(
        self,
        *,
        tenant_id: UUID,
        payload: UpsertReceiptAiAssistFeedback,
    ) -> ReceiptAiAssistFeedbackRecord:
        existing = self._session.scalar(
            select(ReceiptAiAssistFeedback).where(
                ReceiptAiAssistFeedback.tenant_id == tenant_id,
                ReceiptAiAssistFeedback.receipt_import_id == payload.receipt_import_id,
                ReceiptAiAssistFeedback.line_index == payload.line_index,
                ReceiptAiAssistFeedback.created_by_user_id == payload.created_by_user_id,
            )
        )
        now = datetime.now(tz=UTC)
        if existing is None:
            row = ReceiptAiAssistFeedback(
                tenant_id=tenant_id,
                id=uuid4(),
                receipt_import_id=payload.receipt_import_id,
                source_receipt_import_id=payload.receipt_import_id,
                line_index=payload.line_index,
                page_number=payload.page_number,
                raw_text=payload.raw_text[:2000],
                kind_shown=payload.kind_shown[:64],
                vote=payload.vote,
                reason=payload.reason,
                chosen_catalog_name=(payload.chosen_catalog_name[:256] if payload.chosen_catalog_name else None),
                assist_source=payload.assist_source[:64],
                parser_miss=payload.parser_miss,
                created_by_user_id=payload.created_by_user_id,
                updated_at=now,
            )
            self._session.add(row)
        else:
            if existing.source_receipt_import_id is None:
                existing.source_receipt_import_id = payload.receipt_import_id
            existing.page_number = payload.page_number
            existing.raw_text = payload.raw_text[:2000]
            existing.kind_shown = payload.kind_shown[:64]
            existing.vote = payload.vote
            existing.reason = payload.reason
            existing.chosen_catalog_name = payload.chosen_catalog_name[:256] if payload.chosen_catalog_name else None
            existing.assist_source = payload.assist_source[:64]
            existing.parser_miss = payload.parser_miss
            existing.updated_at = now
            row = existing
        self._session.flush()
        return _to_record(row)

    def update_detached(
        self,
        *,
        tenant_id: UUID,
        payload: UpdateDetachedReceiptAiAssistFeedback,
    ) -> ReceiptAiAssistFeedbackRecord | None:
        row = self._session.scalar(
            select(ReceiptAiAssistFeedback).where(
                ReceiptAiAssistFeedback.tenant_id == tenant_id,
                ReceiptAiAssistFeedback.id == payload.feedback_id,
                ReceiptAiAssistFeedback.receipt_import_id.is_(None),
            )
        )
        if row is None:
            return None
        now = datetime.now(tz=UTC)
        row.vote = payload.vote
        row.reason = payload.reason
        row.chosen_catalog_name = payload.chosen_catalog_name[:256] if payload.chosen_catalog_name else None
        if payload.parser_miss is not None:
            row.parser_miss = payload.parser_miss
        row.updated_at = now
        self._session.flush()
        return _to_record(row)

    def list_for_import(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
    ) -> tuple[ReceiptAiAssistFeedbackRecord, ...]:
        rows = self._session.scalars(
            select(ReceiptAiAssistFeedback)
            .where(
                ReceiptAiAssistFeedback.tenant_id == tenant_id,
                ReceiptAiAssistFeedback.receipt_import_id == receipt_import_id,
            )
            .order_by(ReceiptAiAssistFeedback.line_index, ReceiptAiAssistFeedback.updated_at.desc())
        ).all()
        return tuple(_to_record(row) for row in rows)

    def list_detached(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        page_cap: int = 100,
    ) -> PageResult[ReceiptAiAssistFeedbackRecord]:
        limit = min(page.clamped_limit(), page_cap)
        statement = select(ReceiptAiAssistFeedback).where(
            ReceiptAiAssistFeedback.tenant_id == tenant_id,
            ReceiptAiAssistFeedback.receipt_import_id.is_(None),
        )
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_at = datetime.fromisoformat(parts["updated_at"])
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid detached feedback cursor") from exc
            statement = statement.where(
                or_(
                    ReceiptAiAssistFeedback.updated_at < cursor_at,
                    and_(
                        ReceiptAiAssistFeedback.updated_at == cursor_at,
                        ReceiptAiAssistFeedback.id < cursor_id,
                    ),
                )
            )
        statement = statement.order_by(
            ReceiptAiAssistFeedback.updated_at.desc(),
            ReceiptAiAssistFeedback.id.desc(),
        ).limit(limit + 1)
        rows = list(self._session.scalars(statement).all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"updated_at": last.updated_at.isoformat(), "id": str(last.id)})
        return PageResult(items=tuple(_to_record(row) for row in page_rows), next_cursor=next_cursor)
