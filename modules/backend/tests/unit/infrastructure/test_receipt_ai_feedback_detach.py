"""AI assist feedback survives import purge without FK."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from piggies_vetpharma_track.application.use_cases.receipt_ai_assist_feedback import (
    ReceiptAiAssistFeedbackItem,
    _to_item,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptAiAssistFeedback,
)


def test_feedback_item_maps_detached_row() -> None:
    """Detached rows keep provenance on ``source_receipt_import_id``."""
    source = uuid4()
    row = ReceiptAiAssistFeedback(
        tenant_id=uuid4(),
        id=uuid4(),
        receipt_import_id=None,
        source_receipt_import_id=source,
        line_index=0,
        page_number=1,
        raw_text="Line text",
        kind_shown="merchandise",
        vote="up",
        reason=None,
        assist_source="kev",
        parser_miss=False,
        created_by_user_id=uuid4(),
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )
    item: ReceiptAiAssistFeedbackItem = _to_item(row)
    assert item.receipt_import_id is None
    assert item.source_receipt_import_id == source
