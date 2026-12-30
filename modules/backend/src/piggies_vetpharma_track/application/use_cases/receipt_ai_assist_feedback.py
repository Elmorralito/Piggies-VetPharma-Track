"""Store-and-review thumbs feedback for receipt AI assist lines (DEC-RI-6 safe)."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from piggies_vetpharma_track.application.insights_csv import neutralize_csv_cell
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.receipt_ai_assist_feedback import (
    ReceiptAiAssistFeedbackRecord,
    ReceiptAiAssistFeedbackRepository,
    UpdateDetachedReceiptAiAssistFeedback,
    UpsertReceiptAiAssistFeedback,
)
from piggies_vetpharma_track.application.ports.receipt_intelligence import ReceiptImportRepository
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import RECEIPTS_WRITE
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    ReceiptAiAssistFeedbackNotFoundError,
    ReceiptImportStateConflictError,
)
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
)

Vote = Literal["up", "down"]
FeedbackReason = Literal[
    "should_be_noise",
    "should_be_merchandise",
    "wrong_catalog",
    "other",
    "catalog_linked",
]

# Presentation/API keep importing this name.
ReceiptAiAssistFeedbackItem = ReceiptAiAssistFeedbackRecord

_VALID_VOTES = frozenset({"up", "down"})
_VALID_REASONS = frozenset({"should_be_noise", "should_be_merchandise", "wrong_catalog", "other", "catalog_linked"})
_DETACHED_EXPORT_LIMIT = 20_000
_DETACHED_EXPORT_CHUNK = 500
_CSV_HEADERS = (
    "id",
    "source_receipt_import_id",
    "line_index",
    "page_number",
    "raw_text",
    "kind_shown",
    "vote",
    "reason",
    "chosen_catalog_name",
    "assist_source",
    "parser_miss",
    "created_by_user_id",
    "created_at",
    "updated_at",
)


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
    chosen_catalog_name: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateDetachedReceiptAiAssistFeedbackCommand:
    """Correct vote/reason on a detached (import-deleted) feedback row."""

    feedback_id: UUID
    vote: Vote
    reason: FeedbackReason | None = None
    parser_miss: bool | None = None


def _normalize_vote_fields(
    *,
    vote: Vote,
    reason: FeedbackReason | None,
    chosen_catalog_name: str | None = None,
) -> tuple[str | None, str | None]:
    """Return ``(reason, chosen_catalog_name)`` after vote/reason vocabulary checks."""
    if vote not in _VALID_VOTES:
        msg = f"invalid vote: {vote}"
        raise ValueError(msg)
    if reason is not None and reason not in _VALID_REASONS:
        msg = f"invalid reason: {reason}"
        raise ValueError(msg)

    chosen_name = (chosen_catalog_name or "").strip() or None
    if reason == "catalog_linked":
        if vote != "up":
            raise ValueError("catalog_linked requires vote=up")
        if not chosen_name:
            raise ValueError("chosen_catalog_name is required for catalog_linked")
        return "catalog_linked", chosen_name
    if vote == "up":
        return None, None
    return reason, None


class SubmitReceiptAiAssistFeedbackHandler:
    """Persist thumbs feedback for later heuristic review (never auto-tunes live)."""

    def __init__(
        self,
        *,
        feedback: ReceiptAiAssistFeedbackRepository,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._feedback = feedback
        self._imports = imports
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: SubmitReceiptAiAssistFeedbackCommand,
    ) -> ReceiptAiAssistFeedbackItem:
        reason, chosen_name = _normalize_vote_fields(
            vote=command.vote,
            reason=command.reason,
            chosen_catalog_name=command.chosen_catalog_name,
        )

        import_row = self._imports.get(
            tenant_id=context.tenant_id,
            receipt_import_id=command.receipt_import_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=import_row.destination_site_id)),
            RECEIPTS_WRITE,
        )
        if import_row.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            raise ReceiptImportStateConflictError(details={"state": import_row.state})

        raw = command.raw_text.strip()
        if not raw:
            raise ValueError("raw_text is required")

        return self._feedback.upsert_for_line(
            tenant_id=context.tenant_id,
            payload=UpsertReceiptAiAssistFeedback(
                receipt_import_id=command.receipt_import_id,
                line_index=command.line_index,
                page_number=command.page_number,
                raw_text=raw,
                kind_shown=command.kind_shown,
                vote=command.vote,
                reason=reason,
                assist_source=command.assist_source,
                parser_miss=command.parser_miss,
                chosen_catalog_name=chosen_name,
                created_by_user_id=context.user_id,
            ),
        )


class UpdateDetachedReceiptAiAssistFeedbackHandler:
    """Update vote/reason on a detached feedback row (receipts.write on any site)."""

    def __init__(
        self,
        *,
        feedback: ReceiptAiAssistFeedbackRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._feedback = feedback
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: UpdateDetachedReceiptAiAssistFeedbackCommand,
    ) -> ReceiptAiAssistFeedbackItem:
        self._authorizer.assert_any_site_ledger_write(context, RECEIPTS_WRITE)
        reason, chosen_name = _normalize_vote_fields(vote=command.vote, reason=command.reason)

        row = self._feedback.update_detached(
            tenant_id=context.tenant_id,
            payload=UpdateDetachedReceiptAiAssistFeedback(
                feedback_id=command.feedback_id,
                vote=command.vote,
                reason=reason,
                parser_miss=command.parser_miss,
                chosen_catalog_name=chosen_name,
            ),
        )
        if row is None:
            raise ReceiptAiAssistFeedbackNotFoundError()
        return row


def _csv_line(values: list[str]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\r\n").writerow([neutralize_csv_cell(v) for v in values])
    return buffer.getvalue()


def _feedback_row_csv(row: ReceiptAiAssistFeedbackRecord) -> list[str]:
    source = row.source_receipt_import_id
    return [
        str(row.id),
        "" if source is None else str(source),
        str(row.line_index),
        str(row.page_number),
        row.raw_text,
        row.kind_shown,
        row.vote,
        "" if row.reason is None else row.reason,
        "" if row.chosen_catalog_name is None else row.chosen_catalog_name,
        row.assist_source,
        "true" if row.parser_miss else "false",
        str(row.created_by_user_id),
        row.created_at.isoformat(),
        row.updated_at.isoformat(),
    ]


def _rows_to_csv(rows: tuple[ReceiptAiAssistFeedbackRecord, ...]) -> str:
    """Build a BOM + header + body CSV string (unit tests / one-shot exports)."""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    buffer.write(_csv_line(list(_CSV_HEADERS)))
    for row in rows:
        buffer.write(_csv_line(_feedback_row_csv(row)))
    return buffer.getvalue()


class ListDetachedReceiptAiAssistFeedbackHandler:
    """List AI-assist votes whose receipt import was cancelled/deleted (tuning archive)."""

    def __init__(
        self,
        *,
        feedback: ReceiptAiAssistFeedbackRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._feedback = feedback
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, page: PageRequest) -> PageResult[ReceiptAiAssistFeedbackItem]:
        self._authorizer.assert_any_site_ledger_write(context, RECEIPTS_WRITE)
        return self._feedback.list_detached(tenant_id=context.tenant_id, page=page)


class ExportDetachedReceiptAiAssistFeedbackHandler:
    """Stream CSV of detached votes (tenant administrator, up to 20_000 rows)."""

    def __init__(
        self,
        *,
        feedback: ReceiptAiAssistFeedbackRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._feedback = feedback
        self._authorizer = authorizer

    def export_filename(self, *, context: AuthContext) -> str:
        """Authorize and return the attachment file name."""
        self._assert_export(context)
        stamp = datetime.now(tz=UTC).strftime("%Y%m%d")
        return f"receipt-ai-detached-feedback-{stamp}.csv"

    def iter_csv(self, *, context: AuthContext) -> Iterator[str]:
        """UTF-8 CSV body chunks (includes BOM and header); cursor-pages DB reads."""
        self._assert_export(context)
        yield "\ufeff"
        yield _csv_line(list(_CSV_HEADERS))
        cursor: str | None = None
        emitted = 0
        while emitted < _DETACHED_EXPORT_LIMIT:
            remaining = _DETACHED_EXPORT_LIMIT - emitted
            limit = min(_DETACHED_EXPORT_CHUNK, remaining)
            page = self._feedback.list_detached(
                tenant_id=context.tenant_id,
                page=PageRequest(limit=limit, cursor=cursor),
                page_cap=_DETACHED_EXPORT_CHUNK,
            )
            if not page.items:
                break
            for row in page.items:
                yield _csv_line(_feedback_row_csv(row))
                emitted += 1
                if emitted >= _DETACHED_EXPORT_LIMIT:
                    break
            if emitted >= _DETACHED_EXPORT_LIMIT or page.next_cursor is None:
                break
            cursor = page.next_cursor

    def _assert_export(self, context: AuthContext) -> None:
        self._authorizer.assert_tenant_admin(context)
        self._authorizer.assert_any_site_ledger_write(context, RECEIPTS_WRITE)


class ListReceiptAiAssistFeedbackHandler:
    """List stored votes for one import (review surface)."""

    def __init__(
        self,
        *,
        feedback: ReceiptAiAssistFeedbackRepository,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._feedback = feedback
        self._imports = imports
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> tuple[ReceiptAiAssistFeedbackItem, ...]:
        import_row = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=import_row.destination_site_id)),
            RECEIPTS_WRITE,
        )
        return self._feedback.list_for_import(
            tenant_id=context.tenant_id,
            receipt_import_id=receipt_import_id,
        )
