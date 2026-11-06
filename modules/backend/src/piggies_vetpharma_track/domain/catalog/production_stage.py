"""Tenant production stages and whether a product applies to a barn."""

from __future__ import annotations

import re

from piggies_vetpharma_track.domain.catalog.errors import InvalidProductionStageError

_CODE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_NAME_MAX = 128
_DESCRIPTION_MAX = 512


def prepare_production_stage_code(value: str) -> str:
    """Store codes lowercase so CEBA and ceba are the same stage."""
    code = value.strip().lower()
    if _CODE.fullmatch(code) is None:
        raise InvalidProductionStageError(details={"code": value})
    return code


def prepare_production_stage_name(value: str) -> str:
    """Blank or oversized names are rejected."""
    name = value.strip()
    if not name or len(name) > _NAME_MAX:
        raise InvalidProductionStageError(details={"name": value})
    return name


def prepare_production_stage_name_es(value: str | None) -> str | None:
    """Spanish label is optional. Blank clears it."""
    if value is None:
        return None
    name = value.strip()
    if not name:
        return None
    if len(name) > _NAME_MAX:
        raise InvalidProductionStageError(details={"name_es": value})
    return name


def prepare_production_stage_description(value: str | None) -> str | None:
    """Description is optional. Blank clears it."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > _DESCRIPTION_MAX:
        raise InvalidProductionStageError(details={"description": value})
    return text


def product_applies_to_barn(
    product_stage: str | None,
    barn_stage: str | None,
    *,
    product_applies_to_all: bool = False,
    barn_applies_to_all: bool = False,
) -> bool:
    """Blank product or barn stage, or an all-stages tag, does not restrict."""
    if product_stage is None or barn_stage is None:
        return True
    if product_applies_to_all or barn_applies_to_all:
        return True
    return product_stage == barn_stage
