"""Supplier fixture PDFs yield a description and a quantity, without lot text in the name."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from piggies_vetpharma_track.application.ports.receipt_ocr import UnavailableReceiptOcr
from piggies_vetpharma_track.application.use_cases.extract_receipt_document import extract_document
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    SupplierItemCandidate,
    match_supplier_item,
    parse_invoice_date,
    parse_merchandise,
)
from piggies_vetpharma_track.infrastructure.pdf.receipt_pages import PypdfReceiptPageReader

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "receipts"
_READER = PypdfReceiptPageReader()


def _lines(filename: str):
    pdf = (_FIXTURES / filename).read_bytes()
    extracted = extract_document(pdf, UnavailableReceiptOcr(), _READER)
    return extracted, parse_merchandise(
        tuple((line.page_number, line.line_index, line.raw_text) for line in extracted.lines)
    )


def test_ivanagro_receipt_parses_quantity_and_keeps_lot_out_of_the_name() -> None:
    extracted, lines = _lines("Medicamentos_2_-_Ivanagro.pdf")
    assert extracted.invoice_numbers == ("FERI1886814",)
    assert len(extracted.lines) == 38
    assert len(lines) == 1
    line = lines[0]
    assert "PIGGYFAST" in line.description.upper()
    assert "LOTE" not in line.description.upper()
    assert line.quantity == Decimal("2")
    assert line.unit_cost == Decimal("153338")


def test_ivanagro_receipt_with_cant_on_the_name_line_keeps_every_partida() -> None:
    extracted, lines = _lines("Medicamentos_7_-_Ivanagro.pdf")
    assert extracted.invoice_numbers == ("FERI1889419",)
    assert len(lines) == 3
    by_name = {line.description.upper(): line for line in lines}
    flunixina = by_name["FLUNIXINA INY FCO X 100 ML (VECOL)"]
    postcervical = by_name["CATETER ESPONJA POSTCERVICAL (GENERICO)"]
    nulipara = by_name["CATETER ESPONJA NULIPARA X UND GENERICO"]
    assert flunixina.quantity == Decimal("1")
    assert flunixina.unit_cost == Decimal("87418")
    assert "LOTE" not in flunixina.description.upper()
    assert postcervical.quantity == Decimal("30")
    assert postcervical.unit_cost == Decimal("1531")
    assert nulipara.quantity == Decimal("4")
    assert nulipara.unit_cost == Decimal("957")


def test_bioaditivos_receipt_parses_quantity() -> None:
    extracted, lines = _lines("Medicamentos_1_-_Bioaditivos.pdf")
    assert extracted.invoice_numbers == ("BIO19997",)
    assert len(extracted.lines) == 36
    assert len(lines) == 1
    line = lines[0]
    assert line.description.upper().startswith("FORCERIS")
    assert line.quantity == Decimal("2.00")
    assert line.unit_cost == Decimal("288345.00")


def test_description_matches_one_supplier_item() -> None:
    item_id = uuid4()
    other = uuid4()
    matched = match_supplier_item(
        "FORCERIS X 250 ML (166DS)",
        (
            SupplierItemCandidate(item_id=other, name="NUFLOR INY X 100 ML", base_uom="ml"),
            SupplierItemCandidate(item_id=item_id, name="FORCERIS X 250 ML", base_uom="dose"),
        ),
    )
    assert matched is not None
    assert matched.item_id == item_id


def test_every_fixture_reads_each_declared_product_with_a_price() -> None:
    declared = re.compile(r"(?:Número total de partidas|Total items):\s*(\d+)", re.IGNORECASE)
    for path in sorted(_FIXTURES.glob("*.pdf")):
        extracted, lines = _lines(path.name)
        text = "\n".join(line.raw_text for line in extracted.lines)
        match = declared.search(text)
        assert match is not None, path.name
        assert len(lines) == int(match.group(1)), path.name
        assert all(line.quantity > 0 and line.unit_cost is not None for line in lines)
        assert all("LOTE" not in line.description.upper() for line in lines)


def test_invoice_date_is_the_issue_day_and_ignores_the_due_date() -> None:
    ivanagro, _ = _lines("Medicamentos_2_-_Ivanagro.pdf")
    bioaditivos, _ = _lines("Medicamentos_1_-_Bioaditivos.pdf")
    assert parse_invoice_date(tuple(line.raw_text for line in ivanagro.lines)) == date(2026, 8, 10)
    assert parse_invoice_date(tuple(line.raw_text for line in bioaditivos.lines)) == date(2026, 8, 10)
    assert parse_invoice_date(("18/08/2026Fecha Vencimiento:", "Pago 8d 2%Plazo: 18/08/2026")) is None
