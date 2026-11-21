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

_DOM_NOISE = (
    "PBX: 3167700:",
    "FACTURA ELECTRONICA DE VENTA No: FERI---- 1876663",
    "AGROINVERSIONES RB S.A.S 901907649-1 2026 06 02",
    "3117090922 MEDELLIN ANTIOQUIA",
    "VENC.: 30/05/2028LOTE: A426A01 CantLote: 4",
    "DESC %0.00 0.00",
    "0 330.100 0 330.100",
)

_PRODUCT = "11-11-136-0007 1 0 02 37.500 37.500 ALCOHOL BLLA X 3.6 LT- UNIDAD"


def test_boilerplate_filter_and_kev_selection() -> None:
    for sample in _DOM_NOISE:
        assert is_receipt_boilerplate_line(sample), sample
    assert not is_receipt_boilerplate_line(_PRODUCT)

    # Weak header words must not kill real product rows.
    survivors = [
        "PLAZO ENTREGA ALCOHOL BLLA X 3.6 LT 1 37500 37500",
        "CREDITO VETERINARIO AMOXICILINA 500 MG TAB CAJA",
        "PREMEZCLA CERDOS GRANULADO",
    ]
    for sample in survivors:
        assert not is_receipt_boilerplate_line(sample), sample

    candidates = (ReceiptCandidateInput(item_id=uuid4(), name="FLUMEG INY FCO X 100 ML", base_uom="ml"),)
    lines = [
        ReceiptLineInput(line_index=i, page_number=1, raw_text=text)
        for i, text in enumerate((*_DOM_NOISE, _PRODUCT, survivors[2]))
    ]
    scoped = select_receipt_lines_for_triage(lines, candidates=candidates)
    blob = " ".join(row.raw_text.upper() for row in scoped)
    assert "ALCOHOL" in blob
    assert "PREMEZCLA" in blob
    assert all("MEDELLIN" not in row.raw_text.upper() for row in scoped)
    assert any(row.parser_miss for row in scoped)  # name-only PREMEZCLA rescue

    # Numeric crumbs alone never become triage input.
    crumbs = [
        ReceiptLineInput(line_index=0, page_number=1, raw_text="0 330.100 0 330.100"),
        ReceiptLineInput(line_index=1, page_number=1, raw_text="3117090922"),
    ]
    assert select_receipt_lines_for_triage(crumbs) == ()

    fallback = deterministic_receipt_line_fallback(
        receipt_import_id=uuid4(),
        lines=[ReceiptLineInput(line_index=0, page_number=1, raw_text=sample) for sample in _DOM_NOISE[:3]],
        candidates=candidates,
    )
    assert all(row.kind == "noise" for row in fallback.lines)
    disc = deterministic_receipt_line_fallback(
        receipt_import_id=uuid4(),
        lines=[ReceiptLineInput(line_index=0, page_number=1, raw_text="DESC %0.00 0.00")],
        candidates=(),
    )
    assert disc.lines[0].kind in {"discount", "noise"}
