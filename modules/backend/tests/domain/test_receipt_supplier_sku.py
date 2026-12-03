"""Supplier SKU (the bracketed code on feed invoices) binds a row to its catalog item."""

from __future__ import annotations

from uuid import uuid4

from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    SupplierItemCandidate,
    match_supplier_item,
    parse_merchandise,
)

_JASPER = "100000041 4. [031567] GESTACION ADULTAS ESPECIAL 50.0 94 71.553,33 0,0 IVA 5,0 178.883,33 3.577.666,67 PDO"
_ODOO = "[033347] CERDAS DESARROLLO MP PDO 40K 4 $ 79.546,00 5% IVA $ 318.184,00"


def _candidate(name: str, sku: str | None) -> SupplierItemCandidate:
    return SupplierItemCandidate(item_id=uuid4(), name=name, base_uom="kg", supplier_sku=sku)


def test_bracketed_code_is_read_as_the_supplier_sku_not_the_leading_reference() -> None:
    jasper = parse_merchandise(((1, 1, _JASPER),))
    odoo = parse_merchandise(((1, 1, _ODOO),))

    assert [line.supplier_sku for line in jasper] == ["031567"]
    assert [line.supplier_sku for line in odoo] == ["033347"]


def test_rows_without_a_bracketed_code_have_no_supplier_sku() -> None:
    rows = parse_merchandise(((1, 1, "1 AMOXICILINA 500 MG 10 UND 1.000,00 10.000,00"),))

    assert all(line.supplier_sku is None for line in rows)


def test_the_supplier_sku_wins_over_a_name_that_says_otherwise() -> None:
    wanted = _candidate("ALIMENTO ADULTAS", "031567")
    other = _candidate("GESTACION ADULTAS ESPECIAL", "999999")

    found = match_supplier_item("GESTACION ADULTAS ESPECIAL", [other, wanted], supplier_sku="031567")

    assert found is wanted


def test_the_supplier_sku_compares_without_case_or_edge_spaces() -> None:
    wanted = _candidate("ZETA", " ab12cd ")

    assert match_supplier_item("OTRA COSA DISTINTA", [wanted], supplier_sku="AB12CD") is wanted


def test_an_unknown_sku_falls_back_to_the_name() -> None:
    named = _candidate("GESTACION ADULTAS ESPECIAL", None)

    assert match_supplier_item("GESTACION ADULTAS ESPECIAL", [named], supplier_sku="031567") is named


def test_two_items_sharing_a_sku_are_told_apart_by_name_among_themselves() -> None:
    adults = _candidate("GESTACION ADULTAS ESPECIAL", "031567")
    pups = _candidate("PREINICIADOR FASE 2 ESPECIAL", "031567")
    elsewhere = _candidate("GESTACION ADULTAS ESPECIAL PLUS", "000001")

    found = match_supplier_item("PREINICIADOR FASE 2 ESPECIAL", [adults, pups, elsewhere], supplier_sku="031567")

    assert found is pups


def test_two_items_sharing_a_sku_stay_unmatched_when_the_name_cannot_choose() -> None:
    first = _candidate("ALIMENTO UNO", "031567")
    second = _candidate("ALIMENTO DOS", "031567")

    assert match_supplier_item("ALGO TOTALMENTE AJENO", [first, second], supplier_sku="031567") is None


def test_without_a_sku_matching_is_by_name_as_before() -> None:
    named = _candidate("GESTACION ADULTAS ESPECIAL", "031567")

    assert match_supplier_item("GESTACION ADULTAS ESPECIAL", [named]) is named
