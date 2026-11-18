"""Boilerplate OCR must not enter merchandise parse or Kev triage selection."""

from __future__ import annotations

from uuid import uuid4

from piggies_vetpharma_track.domain.receipt_intelligence.boilerplate import is_receipt_boilerplate_line
from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    ReceiptCandidateInput,
    ReceiptLineInput,
    deterministic_receipt_line_fallback,
    select_receipt_lines_for_triage,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import parse_merchandise

_DOM_NOISE = (
    "PBX: 3167700:",
    "FACTURA ELECTRONICA DE VENTA No: FERI---- 1876663",
    "AGROINVERSIONES RB S.A.S 901907649-1 2026 06 02",
    "REPRESENTANTE LEGAL: DIR. DE ENTREGA : CL 5 SUR 32 127 OF 109 MOD Y/O PLAZO FECHA VENCIMIENTO",
    "Credito,8 Días",
    "050001 MEDELLIN 2026 06 10",
    "3117090922 MEDELLIN ANTIOQUIA",
    "VENC.: 30/05/2028LOTE: A426A01 CantLote: 4",
    "VENC.: 30/04/2028LOTE: 9770 CantLote: 1",
    "SON:TRESCIENTOS TREINTA MIL CIEN PESOS ******** 330,100.00",
    "DESC %0.00 0.00",
    "Basado en Ofertas de ventas 165139. Basado en Pedidos de cliente 50360887. Basado en Entregas 403075.",
    "DESDE FERI 1850001 HASTA 2000000",
    "El pago no oportuno de esta, causara intereses de mora mensual equivalente a la tasa maxima legal. "
    "Todo cheque devuelto abonara como sancion el 20% del importe del cheque No se aceptan devoluciones",
    "art.731 del codigo de comercio. El cliente acepta que las personas que firman este titulo valor "
    "lo representan y por lo tanto lo obligan al pago total. El igualmente autoriza ser reportado después de",
    "0 330.100 0 330.100 Productos con cadena frio",
    "5 NOMBRE C.C. Y SELLO",
    "Fabricante de Software: SAP COLOMBIA SAS - 900320612-5",
    "Proveedor Tecnológico: FACTURE SAS - 900399741",
)

_PRODUCT = "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT- UNIDAD"


def test_dom_noise_samples_are_boilerplate() -> None:
    for sample in _DOM_NOISE:
        assert is_receipt_boilerplate_line(sample), sample
    assert not is_receipt_boilerplate_line(_PRODUCT)


def test_parse_merchandise_ignores_dom_noise() -> None:
    rows = [(1, index, text) for index, text in enumerate((*_DOM_NOISE, _PRODUCT))]
    parsed = parse_merchandise(rows)
    assert len(parsed) == 1
    assert parsed[0].line_index == len(_DOM_NOISE)
    assert "ALCOHOL" in parsed[0].description.upper()


def test_kev_selection_drops_noise_and_phone_city_catalog_bait() -> None:
    item_id = uuid4()
    candidates = (
        ReceiptCandidateInput(item_id=item_id, name="FLUMEG INY FCO X 100 ML", base_uom="ml"),
        ReceiptCandidateInput(item_id=uuid4(), name="CURAGAN NL", base_uom="ml"),
    )
    lines = [
        ReceiptLineInput(line_index=index, page_number=1, raw_text=text)
        for index, text in enumerate((*_DOM_NOISE, _PRODUCT))
    ]
    scoped = select_receipt_lines_for_triage(lines, candidates=candidates)
    assert len(scoped) == 1
    assert "ALCOHOL" in scoped[0].raw_text.upper()
    assert scoped[0].parser_miss is False
    assert all("MEDELLIN" not in row.raw_text.upper() for row in scoped)
    assert all("PBX" not in row.raw_text.upper() for row in scoped)

    phone_only = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="3117090922 MEDELLIN ANTIOQUIA"),
    ]
    assert select_receipt_lines_for_triage(phone_only, candidates=candidates) == ()

    fallback = deterministic_receipt_line_fallback(
        receipt_import_id=uuid4(),
        lines=[ReceiptLineInput(line_index=0, page_number=1, raw_text=sample) for sample in _DOM_NOISE[:5]],
        candidates=candidates,
    )
    assert all(row.kind == "noise" for row in fallback.lines)
    assert all(not row.near_matches for row in fallback.lines)
    assert all(row.suggested_item_id is None for row in fallback.lines)


def test_discount_and_lot_rows_are_not_merchandise_selection() -> None:
    lines = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="DESC %0.00 0.00"),
        ReceiptLineInput(line_index=1, page_number=1, raw_text="VENC.: 30/05/2028LOTE: A426A01 CantLote: 4"),
        ReceiptLineInput(line_index=2, page_number=1, raw_text=_PRODUCT),
    ]
    scoped = select_receipt_lines_for_triage(lines)
    assert len(scoped) == 1
    assert "ALCOHOL" in scoped[0].raw_text.upper()
    # Discount is a charge kind when forced through fallback, not merchandise.
    disc = deterministic_receipt_line_fallback(
        receipt_import_id=uuid4(),
        lines=[lines[0]],
        candidates=(),
    )
    assert disc.lines[0].kind in {"discount", "noise"}
    assert disc.lines[0].kind != "merchandise_item"


def test_weak_header_words_do_not_kill_product_rows() -> None:
    """``plazo`` / ``crédito`` / cold-chain wording must not drop real SKU lines."""
    survivors = [
        "PLAZO ENTREGA ALCOHOL BLLA X 3.6 LT 1 37500 37500",
        "CREDITO VETERINARIO AMOXICILINA 500 MG TAB CAJA",
        "CADENA DE FRIO VACUNA PORCINA INY FCO X 50 ML 1 50000 50000",
        "ALCOHOL BLLA X 3.6 LT LOTE: A426A01 1 37500 37500",
    ]
    for sample in survivors:
        assert not is_receipt_boilerplate_line(sample), sample
    lines = [ReceiptLineInput(line_index=i, page_number=1, raw_text=s) for i, s in enumerate(survivors)]
    scoped = select_receipt_lines_for_triage(lines)
    assert len(scoped) >= 2
    blob = " ".join(row.raw_text.upper() for row in scoped)
    assert "ALCOHOL" in blob
    assert "AMOXICILINA" in blob or "VACUNA" in blob


def test_empty_fallback_does_not_dump_numeric_crumbs() -> None:
    crumbs = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="0 330.100 0 330.100"),
        ReceiptLineInput(line_index=1, page_number=1, raw_text="4 CantLote leftover"),
        ReceiptLineInput(line_index=2, page_number=1, raw_text="0 0 0"),
        ReceiptLineInput(line_index=3, page_number=1, raw_text="3117090922"),
    ]
    assert select_receipt_lines_for_triage(crumbs) == ()
    assert all(is_receipt_boilerplate_line(row.raw_text) for row in crumbs)


def test_premezcla_name_only_is_rescued() -> None:
    lines = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="PBX: 300"),
        ReceiptLineInput(line_index=1, page_number=1, raw_text="PREMEZCLA CERDOS GRANULADO"),
    ]
    scoped = select_receipt_lines_for_triage(lines)
    assert len(scoped) == 1
    assert scoped[0].parser_miss is True
    assert "PREMEZCLA" in scoped[0].raw_text.upper()
