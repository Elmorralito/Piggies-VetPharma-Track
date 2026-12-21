"""Port for receipt AI-assist thumbs feedback persistence."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class ReceiptAiAssistFeedbackRecord:  # pylint: disable=too-many-instance-attributes
    """One stored vote for review or export."""

    id: UUID
    receipt_import_id: UUID | None
    source_receipt_import_id: UUID | None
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
    chosen_catalog_name: str | None = None


@dataclass(frozen=True, slots=True)
class UpsertReceiptAiAssistFeedback:  # pylint: disable=too-many-instance-attributes
    """Fields to create or overwrite one user's vote on an assist line."""

    receipt_import_id: UUID
    line_index: int
    page_number: int
    raw_text: str
    kind_shown: str
    vote: str
    reason: str | None
    assist_source: str
    parser_miss: bool
    chosen_catalog_name: str | None
    created_by_user_id: UUID


@dataclass(frozen=True, slots=True)
class UpdateDetachedReceiptAiAssistFeedback:
    """Fields to correct a detached (import-deleted) feedback row."""

    feedback_id: UUID
    vote: str
    reason: str | None
    parser_miss: bool | None
    chosen_catalog_name: str | None


class ReceiptAiAssistFeedbackRepository(Protocol):
    """Tenant-scoped persistence for AI-assist thumbs feedback."""

    def upsert_for_line(
        self,
        *,
        tenant_id: UUID,
        payload: UpsertReceiptAiAssistFeedback,
    ) -> ReceiptAiAssistFeedbackRecord:
        """Create or update the caller's vote on one import line."""

    def update_detached(
        self,
        *,
        tenant_id: UUID,
        payload: UpdateDetachedReceiptAiAssistFeedback,
    ) -> ReceiptAiAssistFeedbackRecord | None:
        """Update a detached row; ``None`` when not found."""

    def list_for_import(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
    ) -> tuple[ReceiptAiAssistFeedbackRecord, ...]:
        """Votes for one receipt import, newest per line first."""

    def list_detached(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        page_cap: int = 100,
    ) -> PageResult[ReceiptAiAssistFeedbackRecord]:
        """Cursor page of votes whose receipt import was cancelled/deleted."""
