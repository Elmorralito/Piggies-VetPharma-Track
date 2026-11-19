"""Store-and-review thumbs feedback for receipt AI assist lines (DEC-RI-6 safe)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.receipt_intelligence import ReceiptImportRepository
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import RECEIPTS_INTAKE
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptAiAssistFeedback,
)

Vote = Literal["up", "down"]
FeedbackReason = Literal["should_be_noise", "should_be_merchandise", "wrong_catalog", "other"]

_VALID_VOTES = frozenset({"up", "down"})
_VALID_REASONS = frozenset({"should_be_noise", "should_be_merchandise", "wrong_catalog", "other"})


@dataclass(frozen=True, slots=True)
class ReceiptAiAssistFeedbackItem:  # pylint: disable=too-many-instance-attributes
    """One stored vote for review."""

    id: UUID
    receipt_import_id: UUID
    line_index: int
    page_number: int
    raw_text: str
    kind_shown: str
    vote: str
    reason: str | None
    assist_source: str
    parser_miss: bool
    created_by_user_id: UUID
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SubmitReceiptAiAssistFeedbackCommand:  # pylint: disable=too-many-instance-attributes
    """Upsert one user's vote on an assist line."""

    receipt_import_id: UUID
    line_index: int
    page_number: int
    raw_text: str
    kind_shown: str
    vote: Vote
    assist_source: str
    parser_miss: bool = False
    reason: FeedbackReason | None = None


class SubmitReceiptAiAssistFeedbackHandler:
    """Persist thumbs feedback for later heuristic review (never auto-tunes live)."""

    def __init__(
        self,
        *,
        session: Session,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._session = session
        self._imports = imports
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: SubmitReceiptAiAssistFeedbackCommand,
    ) -> ReceiptAiAssistFeedbackItem:
        if command.vote not in _VALID_VOTES:
            msg = f"invalid vote: {command.vote}"
            raise ValueError(msg)
        if command.reason is not None and command.reason not in _VALID_REASONS:
            msg = f"invalid reason: {command.reason}"
            raise ValueError(msg)
        if command.vote == "up":
            reason: str | None = None
        else:
            reason = command.reason

        import_row = self._imports.get(
            tenant_id=context.tenant_id,
            receipt_import_id=command.receipt_import_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=import_row.destination_site_id)),
            RECEIPTS_INTAKE,
        )
        if import_row.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            raise ReceiptImportStateConflictError(details={"state": import_row.state})

        raw = command.raw_text.strip()
        if not raw:
            raise ValueError("raw_text is required")

        existing = self._session.scalar(
            select(ReceiptAiAssistFeedback).where(
                ReceiptAiAssistFeedback.tenant_id == context.tenant_id,
                ReceiptAiAssistFeedback.receipt_import_id == command.receipt_import_id,
                ReceiptAiAssistFeedback.line_index == command.line_index,
                ReceiptAiAssistFeedback.created_by_user_id == context.user_id,
            )
        )
        now = datetime.now(tz=UTC)
        if existing is None:
            row = ReceiptAiAssistFeedback(
                tenant_id=context.tenant_id,
                id=uuid4(),
                receipt_import_id=command.receipt_import_id,
                line_index=command.line_index,
                page_number=command.page_number,
                raw_text=raw[:2000],
                kind_shown=command.kind_shown[:64],
                vote=command.vote,
                reason=reason,
                assist_source=command.assist_source[:64],
                parser_miss=command.parser_miss,
                created_by_user_id=context.user_id,
                updated_at=now,
            )
            self._session.add(row)
        else:
            existing.page_number = command.page_number
            existing.raw_text = raw[:2000]
            existing.kind_shown = command.kind_shown[:64]
            existing.vote = command.vote
            existing.reason = reason
            existing.assist_source = command.assist_source[:64]
            existing.parser_miss = command.parser_miss
            existing.updated_at = now
            row = existing
        self._session.flush()
        return _to_item(row)


class ListReceiptAiAssistFeedbackHandler:
    """List stored votes for one import (review surface)."""

    def __init__(
        self,
        *,
        session: Session,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._session = session
        self._imports = imports
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> tuple[ReceiptAiAssistFeedbackItem, ...]:
        import_row = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=import_row.destination_site_id)),
            RECEIPTS_INTAKE,
        )
        rows = self._session.scalars(
            select(ReceiptAiAssistFeedback)
            .where(
                ReceiptAiAssistFeedback.tenant_id == context.tenant_id,
                ReceiptAiAssistFeedback.receipt_import_id == receipt_import_id,
            )
            .order_by(ReceiptAiAssistFeedback.line_index, ReceiptAiAssistFeedback.updated_at.desc())
        ).all()
        return tuple(_to_item(row) for row in rows)


def _to_item(row: ReceiptAiAssistFeedback) -> ReceiptAiAssistFeedbackItem:
    return ReceiptAiAssistFeedbackItem(
        id=row.id,
        receipt_import_id=row.receipt_import_id,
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
    )
