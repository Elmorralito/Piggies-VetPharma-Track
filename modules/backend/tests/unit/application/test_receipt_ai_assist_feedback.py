"""Store-and-review feedback command shaping (no DB)."""

from __future__ import annotations

from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.use_cases.receipt_ai_assist_feedback import (
    _VALID_REASONS,
    _VALID_VOTES,
    SubmitReceiptAiAssistFeedbackCommand,
)


def test_feedback_vote_and_reason_vocab() -> None:
    assert frozenset({"up", "down"}) == _VALID_VOTES
    assert "should_be_noise" in _VALID_REASONS
    assert "should_be_merchandise" in _VALID_REASONS
    cmd = SubmitReceiptAiAssistFeedbackCommand(
        receipt_import_id=uuid4(),
        line_index=0,
        page_number=1,
        raw_text="PBX: 3167700:",
        kind_shown="noise",
        vote="down",
        assist_source="deterministic_fallback",
        reason="should_be_noise",
    )
    assert cmd.vote == "down"
    assert cmd.reason == "should_be_noise"


def test_feedback_request_schema_rejects_bad_vote() -> None:
    from pydantic import ValidationError

    from piggies_vetpharma_track.presentation.api.schemas.receipt_imports import (
        ReceiptAiAssistFeedbackRequestBody,
    )

    with pytest.raises(ValidationError):
        ReceiptAiAssistFeedbackRequestBody(
            line_index=0,
            page_number=1,
            raw_text="x",
            kind_shown="noise",
            vote="sideways",  # type: ignore[arg-type]
            assist_source="kev-0.8b",
        )
