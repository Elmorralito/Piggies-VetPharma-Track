"""Supplier identification-type code and name rules."""

import pytest

from piggies_vetpharma_track.domain.procurement.errors import (
    InvalidSupplierIdentificationNumberError,
    InvalidSupplierIdentifierTypeError,
)
from piggies_vetpharma_track.domain.procurement.identifier_type import (
    ALPHANUMERIC,
    NUMERIC,
    NUMERIC_CHECK_DIGIT,
    assert_identification_number,
    prepare_identifier_data_type,
    prepare_identifier_type_code,
    prepare_identifier_type_name,
    prepare_identifier_type_name_es,
)


def test_identifier_type_code_is_trimmed_and_uppercased() -> None:
    assert prepare_identifier_type_code(" nit ") == "NIT"


def test_blank_identifier_type_code_is_rejected() -> None:
    with pytest.raises(InvalidSupplierIdentifierTypeError):
        prepare_identifier_type_code("  ")


def test_identifier_type_name_is_trimmed() -> None:
    assert prepare_identifier_type_name("  Tax id  ") == "Tax id"


def test_blank_identifier_type_name_is_rejected() -> None:
    with pytest.raises(InvalidSupplierIdentifierTypeError):
        prepare_identifier_type_name(" ")


def test_identifier_type_name_es_blank_clears() -> None:
    assert prepare_identifier_type_name_es(None) is None
    assert prepare_identifier_type_name_es("  ") is None
    assert prepare_identifier_type_name_es("  NIT  ") == "NIT"


def test_missing_data_type_defaults_to_alphanumeric() -> None:
    assert prepare_identifier_data_type(None) == ALPHANUMERIC
    assert prepare_identifier_data_type("  ") == ALPHANUMERIC


def test_unknown_data_type_is_rejected() -> None:
    with pytest.raises(InvalidSupplierIdentifierTypeError):
        prepare_identifier_data_type("ssn")


@pytest.mark.parametrize(
    ("number", "data_type"),
    [
        ("AB1234", ALPHANUMERIC),
        ("123456789", NUMERIC),
        ("900123456-8", NUMERIC_CHECK_DIGIT),
        ("890321567-0", NUMERIC_CHECK_DIGIT),
        ("9001234567-0", NUMERIC_CHECK_DIGIT),
    ],
)
def test_identification_number_matches_data_type(number: str, data_type: str) -> None:
    assert_identification_number(number, data_type)


@pytest.mark.parametrize(
    ("number", "data_type"),
    [
        ("AB-12", ALPHANUMERIC),
        ("12 34", NUMERIC),
        ("12345678-9", NUMERIC_CHECK_DIGIT),
        ("900123456", NUMERIC_CHECK_DIGIT),
        ("900123456-A", NUMERIC_CHECK_DIGIT),
        ("900123456-7", NUMERIC_CHECK_DIGIT),
        ("9001234567-1", NUMERIC_CHECK_DIGIT),
    ],
)
def test_identification_number_rejects_wrong_shape(number: str, data_type: str) -> None:
    with pytest.raises(InvalidSupplierIdentificationNumberError):
        assert_identification_number(number, data_type)
