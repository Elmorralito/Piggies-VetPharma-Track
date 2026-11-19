"""Format-only numeric_check_digit rules for supplier identification numbers."""

import pytest

from piggies_vetpharma_track.domain.procurement.errors import InvalidSupplierIdentificationNumberError
from piggies_vetpharma_track.domain.procurement.identifier_type import (
    NUMERIC_CHECK_DIGIT,
    assert_identification_number,
)


def test_format_allows_any_verification_digit() -> None:
    assert_identification_number("100000001-0", NUMERIC_CHECK_DIGIT)
    assert_identification_number("123456789-1", NUMERIC_CHECK_DIGIT)
    assert_identification_number("900123456-8", NUMERIC_CHECK_DIGIT)


def test_format_rejects_non_matching_shape() -> None:
    with pytest.raises(InvalidSupplierIdentificationNumberError):
        assert_identification_number("12345678-1", NUMERIC_CHECK_DIGIT)
    with pytest.raises(InvalidSupplierIdentificationNumberError):
        assert_identification_number("123456789", NUMERIC_CHECK_DIGIT)
