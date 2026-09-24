"""Unit tests for optional auto-generated short code fields."""

from __future__ import annotations

import re
from uuid import uuid4

from piggies_vetpharma_track.presentation.api.schemas.catalog import (
    CreateInventoryItemRequestBody,
    CreateReferenceProductRequestBody,
)
from piggies_vetpharma_track.presentation.api.schemas.locations import CreateSiteRequest
from piggies_vetpharma_track.presentation.api.schemas.optional_code import (
    blank_to_short_code,
)

_SHORT_HEX = re.compile(r"^[0-9a-f]{8}$")


def test_blank_to_short_code_generates_eight_hex_chars() -> None:
    generated = blank_to_short_code("")
    assert _SHORT_HEX.fullmatch(generated)
    assert blank_to_short_code("  SITE-1  ") == "SITE-1"
    assert _SHORT_HEX.fullmatch(blank_to_short_code(None))


def test_create_product_blank_code_becomes_short_code() -> None:
    body = CreateReferenceProductRequestBody.model_validate(
        {"code": "", "name": "Bag", "item_class": "supply", "base_uom": "kg"},
    )
    assert _SHORT_HEX.fullmatch(body.code)


def test_create_item_omitted_code_stays_none() -> None:
    body = CreateInventoryItemRequestBody.model_validate(
        {"reference_product_id": str(uuid4())},
    )
    assert body.code is None


def test_create_site_preserves_explicit_code() -> None:
    body = CreateSiteRequest.model_validate(
        {"code": "HQ", "name": "Headquarters", "timezone": "UTC"},
    )
    assert body.code == "HQ"
