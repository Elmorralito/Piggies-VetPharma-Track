"""Receipt AI assist batches Kev System One calls so lab CPU stays under timeout."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from uuid import uuid4

from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    ChoiceQuestion,
    NoulAnswer,
    NoulQuestion,
    SystemOneQuestion,
    SystemOneResponse,
)
from piggies_vetpharma_track.application.use_cases.triage_receipt_import import (
    _KEV_LINE_BATCH_SIZE,
    evaluate_receipt_ai_assist,
)
from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import ReceiptLineInput
from piggies_vetpharma_track.infrastructure.ai.kev_systemone_client import NullDecisionClient


class _CountingKev:
    """Records question counts per evaluate call and returns canned merchandise answers."""

    def __init__(self) -> None:
        self.question_counts: list[int] = []

    def evaluate(
        self,
        *,
        state: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        del state
        self.question_counts.append(len(questions))
        answers: dict[str, ChoiceAnswer | NoulAnswer] = {}
        for key, question in questions.items():
            if isinstance(question, ChoiceQuestion):
                if key.endswith("_kind"):
                    choice = "merchandise_item"
                elif key.endswith("_catalog_match"):
                    choice = "unmatched"
                else:
                    choice = next(iter(question.criteria))
                answers[key] = ChoiceAnswer(
                    choice=choice,
                    confidence=Decimal("0.9000"),
                    probabilities={choice: Decimal("0.9000")},
                )
            elif isinstance(question, NoulQuestion):
                answers[key] = NoulAnswer(noul=Decimal("0.0500"))
        return SystemOneResponse(model="kev-latest", answers=answers)


def test_evaluate_receipt_ai_assist_batches_questions_by_line() -> None:
    """Ten merchandise-shaped lines must not go out as one mega System One request."""
    lines = tuple(
        ReceiptLineInput(
            line_index=i,
            page_number=1,
            raw_text=f"PREMIX VITAMINICO {i} 10 KG $12.50 BTO",
        )
        for i in range(10)
    )
    kev = _CountingKev()
    result = evaluate_receipt_ai_assist(
        decision_model=kev,  # type: ignore[arg-type]
        receipt_import_id=uuid4(),
        extracted_lines=lines,
        candidates=(),
    )
    assert result.degraded is False
    assert result.degraded_reason is None
    assert result.source == "kev-0.8b"
    assert result.lines_evaluated == 10
    assert len(kev.question_counts) >= 2
    assert max(kev.question_counts) <= _KEV_LINE_BATCH_SIZE * 3
    # 10 lines / batch 2 → 5 calls (2+2+2+2+2).
    assert len(kev.question_counts) == 5


def test_evaluate_receipt_ai_assist_null_client_still_degrades() -> None:
    result = evaluate_receipt_ai_assist(
        decision_model=NullDecisionClient(),
        receipt_import_id=uuid4(),
        extracted_lines=(ReceiptLineInput(line_index=0, page_number=1, raw_text="PREMIX 10 KG $12.50"),),
        candidates=(),
    )
    assert result.degraded is True
    assert result.degraded_reason == "kev_unconfigured"


def test_evaluate_receipt_ai_assist_retries_single_lines_on_batch_timeout() -> None:
    class _TimeoutOnMultiLineKev(_CountingKev):
        last_failure_reason: str | None = None

        def evaluate(self, *, state: str, questions: Mapping[str, object]) -> SystemOneResponse | None:
            line_ids = {k.split("_", 2)[1] for k in questions if k.startswith("line_")}
            if len(line_ids) > 1:
                self.last_failure_reason = "kev_timeout"
                return None
            self.last_failure_reason = None
            return super().evaluate(state=state, questions=questions)

    lines = (
        ReceiptLineInput(line_index=0, page_number=1, raw_text="PREMIX VITAMINICO A 10 KG $12.50 BTO"),
        ReceiptLineInput(line_index=1, page_number=1, raw_text="PREMIX VITAMINICO B 10 KG $14.00 BTO"),
    )
    kev = _TimeoutOnMultiLineKev()
    result = evaluate_receipt_ai_assist(
        decision_model=kev,  # type: ignore[arg-type]
        receipt_import_id=uuid4(),
        extracted_lines=lines,
        candidates=(),
    )
    assert result.degraded is False
    assert result.source == "kev-0.8b"
    assert result.lines_evaluated == 2
    assert len(kev.question_counts) == 2


def test_evaluate_receipt_ai_assist_stops_early_and_preserves_conn_error() -> None:
    class _ConnErrorKev:
        calls = 0
        last_failure_reason: str | None = None

        def evaluate(self, *, state: str, questions: Mapping[str, object]) -> SystemOneResponse | None:
            del state, questions
            self.calls += 1
            self.last_failure_reason = "kev_conn_error" if self.calls == 1 else "kev_circuit_open"
            return None

    lines = tuple(
        ReceiptLineInput(line_index=i, page_number=1, raw_text=f"PREMIX VITAMINICO {i} 10 KG $12.50 BTO")
        for i in range(6)
    )
    kev = _ConnErrorKev()
    result = evaluate_receipt_ai_assist(
        decision_model=kev,  # type: ignore[arg-type]
        receipt_import_id=uuid4(),
        extracted_lines=lines,
        candidates=(),
    )
    assert result.degraded is True
    assert result.degraded_reason == "kev_conn_error"
    assert kev.calls == 1
