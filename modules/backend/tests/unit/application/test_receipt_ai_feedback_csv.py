"""Detached AI assist feedback CSV shaping."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from piggies_vetpharma_track.application.insights_csv import neutralize_csv_cell, to_csv
from piggies_vetpharma_track.application.ports.receipt_ai_assist_feedback import (
    ReceiptAiAssistFeedbackRecord,
)
from piggies_vetpharma_track.application.use_cases.receipt_ai_assist_feedback import (
    _rows_to_csv,
)


def test_detached_feedback_csv_includes_source_import() -> None:
    source = uuid4()
    row = ReceiptAiAssistFeedbackRecord(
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


def test_csv_exports_neutralize_spreadsheet_formula_triggers() -> None:
    assert neutralize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert neutralize_csv_cell("+1+1") == "'+1+1"
    assert neutralize_csv_cell("-2+3") == "'-2+3"
    assert neutralize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert neutralize_csv_cell("\t=1+1") == "'\t=1+1"
    assert neutralize_csv_cell("\n=1+1") == "'\n=1+1"
    assert neutralize_csv_cell(" \t=1+1") == "' \t=1+1"
    assert neutralize_csv_cell("  =HYPERLINK()") == "'  =HYPERLINK()"
    # Plain signed numbers stay untouched.
    assert neutralize_csv_cell("-12.50") == "-12.50"
    assert neutralize_csv_cell("+42") == "+42"

    insights = to_csv({"note": "=1+1", "delta": "-5.25", "formula_key": "+cmd|x"})
    assert "note,'=1+1" in insights
    assert "delta,-5.25" in insights
    assert "formula_key,'+cmd|x" in insights

    row = ReceiptAiAssistFeedbackRecord(
        id=uuid4(),
        receipt_import_id=None,
        source_receipt_import_id=None,
        line_index=1,
        page_number=1,
        raw_text='=HYPERLINK("http://evil")',
        kind_shown="item",
        vote="down",
        reason="@SUM(1,2)",
        assist_source="kev",
        parser_miss=False,
        created_by_user_id=uuid4(),
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )
    exported = _rows_to_csv((row,))
    assert "'=HYPERLINK(" in exported
    assert "'@SUM(1,2)" in exported
