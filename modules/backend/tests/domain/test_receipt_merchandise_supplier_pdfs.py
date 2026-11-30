"""Golden merchandise extraction across Colombian supplier PDF layouts."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    ReceiptLineInput,
    deterministic_receipt_line_fallback,
    select_receipt_lines_for_triage,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import parse_merchandise
from piggies_vetpharma_track.infrastructure.pdf.receipt_pages import PypdfReceiptPageReader

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "receipts"
_READER = PypdfReceiptPageReader()


def _rows(pdf_name: str) -> tuple[tuple[int, int, str], ...]:
    path = _FIXTURES / pdf_name
    extraction = _READER.read_pages(path.read_bytes())
    rows: list[tuple[int, int, str]] = []
    for page in extraction.pages:
        for index, line in enumerate(page.text.splitlines()):
            rows.append((page.page_number, index, line))
    return tuple(rows)


def _names(pdf_name: str) -> list[str]:
    return [line.description.upper() for line in parse_merchandise(_rows(pdf_name))]


@pytest.mark.parametrize(
    ("pdf_name", "expected_count", "must_include"),
    [
        ("Medicamentos_1_-_Colanta.pdf", 1, ("CATETER SPIR.NELSONAZ-CERDO",)),
        ("Medicamentos_6_-_Colanta.pdf", 1, ("JERINGA DES. X2ML",)),
        (
            "Medicamentos_7_-_Colanta.pdf",
            2,
            ("VACUNA CIRCUMVENT+MICOP X 50 DS MSD", "CHAPETA NARANJA 25FD ACP"),
        ),
        ("Medicamentos_2_-_Agralba.pdf", 11, ("DECOMOTON - N X10ML. CALIER", "VAC. CIRCUMVENT PCVM X 50 DOSIS")),
        ("Medicamentos_4_-_Amerivet.pdf", 1, ("POLIMEVE SOLUBLE SOBRE X 100 GR",)),
        ("Medicamentos_10_-_AgroPic.pdf", 1, ("CATETER POST-CERVICAL ESPUMA ADULTA",)),
        ("Medicamentos_3b_-_Ivanagro_Liptosa.pdf", 4, ("LIPTOSA NIDO TO BTO X 25 KG", "PIGGYFAST ORAL BTO X 10 KG")),
        ("Medicamentos_5b_-_Ivanagro_Zuprevo.pdf", 2, ("ZUPREVO 40 INY FCO X 100 ML", "PIGGYFAST ORAL BTO X 10 KG")),
        ("Medicamentos_8_-_Ivanagro.pdf", 1, ("PIGGYFAST ORAL BTO X 10 KG",)),
        ("Medicamentos_9_-_Ivanagro.pdf", 4, ("NEVERA ICOPOR X 14 LT", "CATETER ESPONJA NULIPARA")),
        ("Medicamentos_11_-_Ivanagro.pdf", 1, ("PIGGYFAST ORAL BTO X 10 KG",)),
        ("Medicamentos_10_-_Bioaditivos.pdf", 1, ("FORCERIS X 250 ML",)),
        ("Medicamentos_1_-_Colanta_1.pdf", 1, ("VACUNA CIRCUMVENT+MICOP X 50 DS MSD",)),
        ("Medicamentos_1_-_Ivanagro_1.pdf", 15, ("DOBESAN CNE X 20 LT", "NEVERA ICOPOR X 14 LT")),
    ],
)
def test_supplier_pdf_merchandise_counts(
    pdf_name: str,
    expected_count: int,
    must_include: tuple[str, ...],
) -> None:
    names = _names(pdf_name)
    assert len(names) == expected_count
    for needle in must_include:
        assert any(needle in name for name in names), names


def test_colanta_chapeta_qty_and_unit() -> None:
    parsed = parse_merchandise(_rows("Medicamentos_7_-_Colanta.pdf"))
    chapeta = next(line for line in parsed if "CHAPETA" in line.description.upper())
    assert chapeta.quantity == Decimal("200")
    assert chapeta.unit_cost == Decimal("99")


def test_amerivet_polimeve_qty_and_unit() -> None:
    parsed = parse_merchandise(_rows("Medicamentos_4_-_Amerivet.pdf"))
    assert len(parsed) == 1
    assert parsed[0].quantity == Decimal("4")
    assert parsed[0].unit_cost == Decimal("49162")


def test_agropic_cateter_qty_and_unit() -> None:
    parsed = parse_merchandise(_rows("Medicamentos_10_-_AgroPic.pdf"))
    assert len(parsed) == 1
    assert parsed[0].quantity == Decimal("50")
    assert parsed[0].unit_cost == Decimal("1646")


def test_triage_aligns_with_merchandise_for_colanta_chapeta() -> None:
    rows = _rows("Medicamentos_7_-_Colanta.pdf")
    lines = tuple(
        ReceiptLineInput(line_index=line_index, page_number=page, raw_text=text) for page, line_index, text in rows
    )
    selected = select_receipt_lines_for_triage(lines)
    assert len(selected) == 2
    assert all(not row.parser_miss for row in selected)
    assist = deterministic_receipt_line_fallback(
        receipt_import_id=uuid4(),
        lines=selected,
        candidates=(),
    )
    kinds = {row.kind for row in assist.lines}
    assert kinds == {"merchandise_item"}
    joined = " | ".join(row.raw_text.upper() for row in assist.lines)
    assert "CHAPETA NARANJA" in joined
    assert "CIRCUMVENT" in joined


def test_agralba_does_not_rescue_legal_footer() -> None:
    rows = _rows("Medicamentos_2_-_Agralba.pdf")
    lines = tuple(
        ReceiptLineInput(line_index=line_index, page_number=page, raw_text=text) for page, line_index, text in rows
    )
    selected = select_receipt_lines_for_triage(lines)
    assert len(selected) == 11
    assert all(not row.parser_miss for row in selected)
    manga = next(row for row in selected if "MANGA" in row.raw_text.upper())
    assist = deterministic_receipt_line_fallback(
        receipt_import_id=uuid4(),
        lines=(manga,),
        candidates=(),
    )
    assert assist.lines[0].kind == "merchandise_item"
