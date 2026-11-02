"""Production stage codes and barn matching."""

import pytest

from piggies_vetpharma_track.domain.catalog.errors import InvalidProductionStageError
from piggies_vetpharma_track.domain.catalog.production_stage import (
    prepare_production_stage_code,
    prepare_production_stage_description,
    product_applies_to_barn,
)


def test_code_is_stored_lowercase() -> None:
    assert prepare_production_stage_code(" Ceba ") == "ceba"


def test_blank_code_is_rejected() -> None:
    with pytest.raises(InvalidProductionStageError):
        prepare_production_stage_code(" ")


def test_blank_description_clears() -> None:
    assert prepare_production_stage_description(None) is None
    assert prepare_production_stage_description("  ") is None
    assert prepare_production_stage_description(" Finisher barns ") == "Finisher barns"


def test_blank_product_or_barn_does_not_restrict() -> None:
    assert product_applies_to_barn(None, "ceba")
    assert product_applies_to_barn("ceba", None)


def test_all_stages_tag_matches_any_barn() -> None:
    assert product_applies_to_barn("ambos", "ceba", product_applies_to_all=True)
    assert product_applies_to_barn("cria", "ambos", barn_applies_to_all=True)


def test_specific_stages_must_match() -> None:
    assert product_applies_to_barn("ceba", "ceba")
    assert not product_applies_to_barn("ceba", "cria")
