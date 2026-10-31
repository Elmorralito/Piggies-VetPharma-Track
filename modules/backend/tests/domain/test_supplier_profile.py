"""Optional supplier identification and contact channels."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.procurement.errors import InvalidSupplierContactError
from piggies_vetpharma_track.domain.procurement.supplier_profile import (
    SupplierContactDraft,
    distinct_industries,
    prepare_identification_number,
    prepare_industry,
    prepare_supplier_contacts,
)


def test_blank_industry_is_absent() -> None:
    assert prepare_industry(None) is None
    assert prepare_industry("  ") is None
    assert prepare_industry("  Farmacéutica ") == "Farmacéutica"


def test_industries_collapse_case_and_sort() -> None:
    assert distinct_industries(["feed", "Feed", "  Veterinaria ", None, ""]) == ("Feed", "Veterinaria")


def test_blank_identification_number_is_absent() -> None:
    assert prepare_identification_number(None) is None
    assert prepare_identification_number("  ") is None
    assert prepare_identification_number(" 900.123.456 ") == "900.123.456"


def test_blank_contacts_are_dropped() -> None:
    assert (
        prepare_supplier_contacts(
            [SupplierContactDraft(name="  ", phone=None, email="", webpage=None, is_primary=False)]
        )
        == ()
    )


def test_first_contact_becomes_main_and_webpage_gains_scheme() -> None:
    result = prepare_supplier_contacts(
        [
            SupplierContactDraft(
                name="Desk",
                phone="+57 300 000",
                email="buy@example.com",
                webpage="example.com/orders",
                is_primary=False,
            )
        ]
    )
    assert len(result) == 1
    assert result[0].is_primary is True
    assert result[0].webpage == "https://example.com/orders"


def test_two_main_contacts_are_rejected() -> None:
    with pytest.raises(InvalidSupplierContactError):
        prepare_supplier_contacts(
            [
                SupplierContactDraft("A", None, None, None, True),
                SupplierContactDraft("B", None, None, None, True),
            ]
        )


def test_invalid_email_is_rejected() -> None:
    with pytest.raises(InvalidSupplierContactError):
        prepare_supplier_contacts([SupplierContactDraft(None, None, "not-an-email", None, False)])
