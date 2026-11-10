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
    names_describe_same_product,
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
    assert len(extracted.lines) == 41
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


def test_ivanagro_line_discount_gives_net_unit_price_and_drops_the_column_header() -> None:
    extracted, lines = _lines("Medicamentos_8_-_Ivanagro.pdf")
    assert extracted.invoice_numbers == ("FERI1893386",)
    assert len(lines) == 1
    line = lines[0]
    assert line.description == "Circumvent Pcv M Iny Fco X 100 Ml 50 Dos"
    assert line.quantity == Decimal("3")
    assert line.unit_cost == Decimal("223364.67")


def test_name_on_the_cant_row_ignores_customer_header_labels_above_it() -> None:
    extracted, lines = _lines("Medicamentos_5_-_Ivanagro.pdf")
    assert extracted.invoice_numbers == ("FERI1888317",)
    assert len(lines) == 1
    line = lines[0]
    assert line.description == "Chapeta Porcina Pp X 2 Piezas"
    assert line.quantity == Decimal("600")
    assert line.unit_cost == Decimal("113")


def test_ivanagro_receipt_prices_a_discount_that_sits_on_the_code_row() -> None:
    extracted, lines = _lines("Medicamentos_10_-_Ivanagro.pdf")
    assert extracted.invoice_numbers == ("FERI1894857",)
    by_name = {line.description: line for line in lines}
    assert by_name["Piggyfast Oral Bto X 10 Kg"].unit_cost == Decimal("153337.50")
    assert by_name["Cateter Esponja Nulipara X Und Generico"].quantity == Decimal("20")
    assert by_name["Cateter Esponja Nulipara X Und Generico"].unit_cost == Decimal("957.00")
    assert by_name["Cateter Esponja Postcervical (generico)"].unit_cost == Decimal("1531.20")


def test_discount_on_the_code_row_prices_the_line_above_it() -> None:
    lines = parse_merchandise(
        (
            (1, 0, "Cateter Esponja Nulipara X Und Generico LOTE: 01 CANT: 20 VENC: 30/12/2030"),
            (1, 1, "20 100000001035 20 0.00% 0% 1.100 19.140"),
        )
    )
    assert len(lines) == 1
    assert lines[0].description == "Cateter Esponja Nulipara X Und Generico"
    assert lines[0].quantity == Decimal("20")
    assert lines[0].unit_cost == Decimal("957.00")


def test_discount_fallback_needs_a_total_below_the_gross_amount() -> None:
    def parse(row: str) -> Decimal | None:
        return parse_merchandise(((1, 0, "Vacuna Ejemplo X 10 Ds"), (1, 1, row)))[0].unit_cost

    assert parse("10 100000000748 LOTE: A1 CANT: 2 VENC: 2 0% 1.000 1.800") == Decimal("900.00")
    assert parse("10 100000000748 LOTE: A1 CANT: 2 VENC: 2 0% 1.000 2.500") is None
    assert parse("10 100000000748 LOTE: A1 CANT: 2 VENC: 2 0% 1.000 900") is None


def test_bioaditivos_receipt_parses_quantity() -> None:
    extracted, lines = _lines("Medicamentos_1_-_Bioaditivos.pdf")
    assert extracted.invoice_numbers == ("BIO19997",)
    assert len(extracted.lines) == 37
    assert len(lines) == 1
    line = lines[0]
    assert line.description.upper().startswith("FORCERIS")
    assert line.quantity == Decimal("2.00")
    assert line.unit_cost == Decimal("288345.00")


def test_colanta_tabular_row_reconciles_quantity_and_unit_price() -> None:
    extracted, lines = _lines("Medicamentos_1_-_Colanta.pdf")
    assert extracted.invoice_numbers == ("520A45090",)
    assert extracted.submission_blocked is False
    assert len(lines) == 1
    line = lines[0]
    assert line.description == "VACUNA CIRCUMVENT+MICOP X 50 DS MSD"
    assert line.quantity == Decimal("4")
    assert line.unit_cost == Decimal("224335")


def test_tabular_row_with_a_tax_rate_reconciles_against_the_taxed_total() -> None:
    lines = parse_merchandise(((1, 0, "1 0123 JERINGA X 10 ML 2 1.000 19 2.380"),), tax_rates=(Decimal("19"),))
    assert len(lines) == 1
    assert lines[0].description == "JERINGA X 10 ML"
    assert lines[0].quantity == Decimal("2")
    assert lines[0].unit_cost == Decimal("1000")


def test_tabular_row_with_two_reconciling_pairs_is_not_guessed() -> None:
    assert parse_merchandise(((1, 0, "1 VACUNA ABC 2 3 4 6 12"),)) == ()


def test_tabular_shape_is_not_read_when_the_document_uses_cant_rows() -> None:
    rows = (
        (1, 0, "Piggyfast Oral Bto X 10 Kg"),
        (1, 1, "LOTE: 26060258 CANT: 2 VENC: 16/06/2027"),
        (1, 2, "1 04669 VACUNA ABC X 50 DS 4 0 224.335 897.340"),
    )
    lines = parse_merchandise(rows)
    assert [line.description for line in lines] == ["Piggyfast Oral Bto X 10 Kg"]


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


_UNDECLARED_COUNTS = {"Medicamentos_1_-_Colanta.pdf": 1}


def test_every_fixture_reads_each_declared_product_with_a_price() -> None:
    declared = re.compile(r"(?:Número total de partidas|Total items):\s*(\d+)", re.IGNORECASE)
    for path in sorted(_FIXTURES.glob("*.pdf")):
        extracted, lines = _lines(path.name)
        text = "\n".join(line.raw_text for line in extracted.lines)
        match = declared.search(text)
        expected = _UNDECLARED_COUNTS.get(path.name)
        if expected is None:
            assert match is not None, path.name
            expected = int(match.group(1))
        assert len(lines) == expected, path.name
        assert all(line.quantity > 0 and line.unit_cost is not None for line in lines)
        assert all("LOTE" not in line.description.upper() for line in lines)


def test_invoice_date_is_the_issue_day_and_ignores_the_due_date() -> None:
    ivanagro, _ = _lines("Medicamentos_2_-_Ivanagro.pdf")
    bioaditivos, _ = _lines("Medicamentos_1_-_Bioaditivos.pdf")
    assert parse_invoice_date(tuple(line.raw_text for line in ivanagro.lines)) == date(2026, 8, 10)
    assert parse_invoice_date(tuple(line.raw_text for line in bioaditivos.lines)) == date(2026, 8, 10)
    assert parse_invoice_date(("18/08/2026Fecha Vencimiento:", "Pago 8d 2%Plazo: 18/08/2026")) is None


def test_invoice_date_reads_an_expedition_column_header() -> None:
    colanta, _ = _lines("Medicamentos_1_-_Colanta.pdf")
    assert parse_invoice_date(tuple(line.raw_text for line in colanta.lines)) == date(2026, 9, 5)
    assert parse_invoice_date(("Fecha Expedición: 2026-09-05",)) == date(2026, 9, 5)


def test_pack_wording_and_typos_do_not_make_a_new_product() -> None:
    assert names_describe_same_product("Curagan Nl To Asl X 375 Ml", "CURAGAN NL X 375 ML")
    assert names_describe_same_product("Nuflor Iny Fco X 100 Ml", "NUFLOR INY X 100ML")
    assert names_describe_same_product("FORERIS x 250 ML", "FORCERIS X 250 ML (166DS)")


def test_different_variants_stay_separate_products() -> None:
    assert not names_describe_same_product("Virkon Lsp Blla X 5 Lt (farm Fluids)", "VIRKON LSP X 20L")
    assert not names_describe_same_product("LAPIZ MARCADOR RAIDEX ROJO", "LAPIZ MARCADOR RAIDEX VERDE")
    assert not names_describe_same_product(
        "Aguja Sutura Curva Grande Pte X 12 Und", "Aguja Sutura Curva Mediana Pte X 12 Und"
    )
    assert not names_describe_same_product(
        "Cateter Esponja Nulipara X Und Generico", "Cateter Esponja Postcervical (generico)"
    )
    assert not names_describe_same_product("Flumeg Iny Fco X 100 Ml", "FLUNIXINA INY")
    assert not names_describe_same_product("Porcilis Glasser Iny Fco X 50 Ml", "Porcilis Coliclos Iny Fco X 50 Ml")
    assert not names_describe_same_product("Porcilis", "Porcilis Glasser Iny Fco X 50 Ml")


def test_a_near_duplicate_binds_to_the_existing_item_only_when_it_is_unambiguous() -> None:
    curagan = SupplierItemCandidate(item_id=uuid4(), name="CURAGAN NL X 375 ML", base_uom="ea")
    other = SupplierItemCandidate(item_id=uuid4(), name="NUFLOR INY X 100ML", base_uom="ml")
    assert match_supplier_item("Curagan Nl To Asl X 375 Ml", [curagan, other]) is curagan
    asl = SupplierItemCandidate(item_id=uuid4(), name="Curagan Nl Asl X 375 Ml", base_uom="ea")
    tube = SupplierItemCandidate(item_id=uuid4(), name="Curagan Nl To X 375 Ml", base_uom="ea")
    assert match_supplier_item("Curagan Nl X 375 Ml", [asl, tube]) is None
    assert match_supplier_item("Flumeg Iny Fco X 100 Ml", [curagan, other]) is None
