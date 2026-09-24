"""Static reference catalog loader tests."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.platform.errors import UnknownReferenceCodeError
from piggies_vetpharma_track.reference import (
    ENABLED_LANGUAGE_CODES,
    countries,
    currencies,
    currency_for_country,
    enabled_languages,
    geo,
    languages,
    require_country,
    require_currency,
    require_timezone,
    timezones,
    timezones_for_country,
)


def test_geo_dictionary_loads() -> None:
    catalog = geo()
    assert "countries" in catalog
    assert "currencies" in catalog
    assert "timezones" in catalog
    assert "CO" in catalog["countries"]
    assert catalog["countries"]["CO"]["currency"]["code"] == "COP"
    assert "America/Bogota" in {tz["id"] for tz in catalog["countries"]["CO"]["timezones"]}


def test_reference_lists() -> None:
    assert len(countries()) >= 1
    assert len(timezones()) >= 1
    assert len(currencies()) >= 1
    assert len(languages()) >= 1
    assert {"en", "es"} <= set(ENABLED_LANGUAGE_CODES)
    assert {row["code"] for row in enabled_languages()} == {"en", "es"}


def test_country_helpers() -> None:
    assert require_country("co") == "CO"
    assert require_timezone("America/Bogota") == "America/Bogota"
    assert require_currency("cop") == "COP"
    assert currency_for_country("CO")["code"] == "COP"
    ids = {tz["id"] for tz in timezones_for_country("CO")}
    assert "America/Bogota" in ids


def test_require_unknown_currency() -> None:
    with pytest.raises(UnknownReferenceCodeError) as exc:
        require_currency("ZZZ")
    assert exc.value.error_code == "UNKNOWN_REFERENCE_CODE"
    assert exc.value.details["catalog"] == "currencies"
