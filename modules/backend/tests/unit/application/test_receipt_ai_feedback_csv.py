"""Detached AI assist feedback CSV shaping."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from piggies_vetpharma_track.application.use_cases.receipt_ai_assist_feedback import (
    _rows_to_csv,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptAiAssistFeedback,
)


def test_detached_feedback_csv_includes_source_import() -> None:
    source = uuid4()
    row = ReceiptAiAssistFeedback(
        tenant_id=uuid4(),
        id=uuid4(),
        receipt_import_id=None,
        source_receipt_import_id=source,
        line_index=2,
        page_number=1,
        raw_text="Line, with comma",
        kind_shown="noise",
        vote="down",
        reason="should_be_noise",
        assist_source="kev",
        parser_miss=True,
        created_by_user_id=uuid4(),
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )
    text = _rows_to_csv((row,))
    assert text.startswith("\ufeff")
    assert str(source) in text
    assert '"Line, with comma"' in text
    assert "should_be_noise" in text
