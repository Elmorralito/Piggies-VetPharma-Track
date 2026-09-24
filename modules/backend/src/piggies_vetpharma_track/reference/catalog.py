"""Load and validate static reference catalogs (geo dictionary + languages)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from piggies_vetpharma_track.domain.platform.errors import UnknownReferenceCodeError

_DIR = Path(__file__).resolve().parent

# Product UI enables English + Spanish only (full languages.json still shipped).
ENABLED_LANGUAGE_CODES: frozenset[str] = frozenset({"en", "es"})


def _load(name: str) -> dict[str, Any]:
    path = _DIR / name
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise TypeError(f"reference catalog {name} must be a JSON object")
    return data


@lru_cache(maxsize=1)
def geo() -> dict[str, Any]:
    """Combined country → currency/timezone dictionary plus indexed catalogs."""
    return _load("geo.json")


@lru_cache(maxsize=1)
def countries_by_code() -> dict[str, dict[str, Any]]:
    """function countries_by_code."""
    return {str(code).upper(): row for code, row in geo()["countries"].items()}


@lru_cache(maxsize=1)
def currencies_by_code() -> dict[str, dict[str, Any]]:
    """function currencies_by_code."""
    return {str(code).upper(): row for code, row in geo()["currencies"].items()}


@lru_cache(maxsize=1)
def timezones_by_id() -> dict[str, dict[str, Any]]:
    """function timezones_by_id."""
    return {str(tz_id): row for tz_id, row in geo()["timezones"].items()}


@lru_cache(maxsize=1)
def countries() -> tuple[dict[str, Any], ...]:
    """function countries."""
    rows = sorted(countries_by_code().values(), key=lambda row: str(row["name"]))
    return tuple(rows)


@lru_cache(maxsize=1)
def timezones() -> tuple[dict[str, Any], ...]:
    """function timezones."""
    rows = sorted(timezones_by_id().values(), key=lambda row: str(row["id"]))
    return tuple(rows)


@lru_cache(maxsize=1)
def currencies() -> tuple[dict[str, Any], ...]:
    """function currencies."""
    rows = sorted(currencies_by_code().values(), key=lambda row: str(row["code"]))
    return tuple(rows)


@lru_cache(maxsize=1)
def languages() -> tuple[dict[str, Any], ...]:
    """function languages."""
    raw = _load("languages.json")
    return tuple(raw["languages"])


@lru_cache(maxsize=1)
def country_codes() -> frozenset[str]:
    """function country_codes."""
    return frozenset(countries_by_code().keys())


@lru_cache(maxsize=1)
def timezone_ids() -> frozenset[str]:
    """function timezone_ids."""
    return frozenset(timezones_by_id().keys())


@lru_cache(maxsize=1)
def currency_codes() -> frozenset[str]:
    """function currency_codes."""
    return frozenset(currencies_by_code().keys())


@lru_cache(maxsize=1)
def language_codes() -> frozenset[str]:
    """function language_codes."""
    return frozenset(str(row["code"]).lower() for row in languages())


def enabled_languages() -> tuple[dict[str, Any], ...]:
    """Languages enabled in the product UI (EN + ES)."""
    return tuple(row for row in languages() if str(row["code"]).lower() in ENABLED_LANGUAGE_CODES)


def country_entry(code: str) -> dict[str, Any] | None:
    """function country_entry."""
    return countries_by_code().get(code.strip().upper())


def timezones_for_country(code: str) -> tuple[dict[str, Any], ...]:
    """function timezones_for_country."""
    entry = country_entry(code)
    if not entry:
        return ()
    return tuple(entry.get("timezones") or ())


def currency_for_country(code: str) -> dict[str, Any] | None:
    """function currency_for_country."""
    entry = country_entry(code)
    if not entry:
        return None
    return entry.get("currency")


def is_known_country(code: str) -> bool:
    """function is_known_country."""
    return code.strip().upper() in country_codes()


def is_known_timezone(timezone_id: str) -> bool:
    """function is_known_timezone."""
    return timezone_id.strip() in timezone_ids()


def is_known_currency(code: str) -> bool:
    """function is_known_currency."""
    return code.strip().upper() in currency_codes()


def is_known_language(code: str) -> bool:
    """function is_known_language."""
    return code.strip().lower() in language_codes()


def require_country(code: str) -> str:
    """function require_country."""
    normalized = code.strip().upper()
    if not is_known_country(normalized):
        raise UnknownReferenceCodeError(
            message=f"Unknown country code: {normalized}",
            details={"catalog": "countries", "code": normalized},
        )
    return normalized


def require_timezone(timezone_id: str) -> str:
    """function require_timezone."""
    normalized = timezone_id.strip()
    if not is_known_timezone(normalized):
        raise UnknownReferenceCodeError(
            message=f"Unknown timezone: {normalized}",
            details={"catalog": "timezones", "code": normalized},
        )
    return normalized


def require_currency(code: str) -> str:
    """function require_currency."""
    normalized = code.strip().upper()
    if not is_known_currency(normalized):
        raise UnknownReferenceCodeError(
            message=f"Unknown currency code: {normalized}",
            details={"catalog": "currencies", "code": normalized},
        )
    return normalized
