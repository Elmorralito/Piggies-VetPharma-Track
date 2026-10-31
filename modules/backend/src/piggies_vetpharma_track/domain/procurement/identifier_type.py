"""Tenant-defined kinds of supplier identification number."""

from __future__ import annotations

import re

from piggies_vetpharma_track.domain.procurement.errors import (
    InvalidSupplierIdentificationNumberError,
    InvalidSupplierIdentifierTypeError,
)

_CODE_MAX = 32
_NAME_MAX = 128
_NUMBER_MAX = 64

ALPHANUMERIC = "alphanumeric"
NUMERIC = "numeric"
NUMERIC_CHECK_DIGIT = "numeric_check_digit"
IDENTIFIER_DATA_TYPES = frozenset({ALPHANUMERIC, NUMERIC, NUMERIC_CHECK_DIGIT})

_ALPHANUMERIC = re.compile(r"^[A-Za-z0-9]+$")
_NUMERIC = re.compile(r"^[0-9]+$")
# 9 to 15 digits, a hyphen, and the DIAN verification digit. Weights run from the
# right, so a 10-digit body multiplies its first digit by 43. Example: 900123456-8.
_CHECK_DIGIT = re.compile(r"^[0-9]{9,15}-[0-9]$")
_CHECK_WEIGHTS = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)


def prepare_identifier_type_code(value: str) -> str:
    """Store codes in uppercase so NIT and nit are the same option."""
    code = value.strip().upper()
    if not code or len(code) > _CODE_MAX:
        raise InvalidSupplierIdentifierTypeError("Identification type code is not valid")
    return code


def prepare_identifier_type_name(value: str) -> str:
    """Blank or oversized names are rejected."""
    name = value.strip()
    if not name or len(name) > _NAME_MAX:
        raise InvalidSupplierIdentifierTypeError("Identification type name is not valid")
    return name


def prepare_identifier_type_name_es(value: str | None) -> str | None:
    """Optional Spanish display label. Blank clears to NULL."""
    if value is None:
        return None
    name = value.strip()
    if not name:
        return None
    if len(name) > _NAME_MAX:
        raise InvalidSupplierIdentifierTypeError("Identification type Spanish name is not valid")
    return name


def prepare_identifier_data_type(value: str | None) -> str:
    """Missing data type means alphanumeric. Unknown values are rejected."""
    if value is None or not value.strip():
        return ALPHANUMERIC
    kind = value.strip().lower()
    if kind not in IDENTIFIER_DATA_TYPES:
        raise InvalidSupplierIdentifierTypeError("Identification type data type is not valid")
    return kind


def assert_identification_number(number: str, data_type: str) -> None:
    """Reject a number that does not match the type's data type. The value stays text."""
    if len(number) > _NUMBER_MAX:
        raise InvalidSupplierIdentificationNumberError(details={"data_type": data_type})
    if data_type == ALPHANUMERIC and _ALPHANUMERIC.fullmatch(number):
        return
    if data_type == NUMERIC and _NUMERIC.fullmatch(number):
        return
    if data_type == NUMERIC_CHECK_DIGIT and _check_digit_matches(number):
        return
    raise InvalidSupplierIdentificationNumberError(details={"data_type": data_type})


def _check_digit_matches(number: str) -> bool:
    if _CHECK_DIGIT.fullmatch(number) is None:
        return False
    body, digit = number.split("-")
    return _verification_digit(body) == digit


def _verification_digit(body: str) -> str:
    """DIAN mod 11. Weights align from the right; the 10th digit uses 43."""
    total = sum(weight * int(digit) for weight, digit in zip(_CHECK_WEIGHTS, reversed(body), strict=False))
    remainder = total % 11
    if remainder < 2:
        return str(remainder)
    return str(11 - remainder)
