"""Unit tests for location production-stage inheritance."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from piggies_vetpharma_track.infrastructure.persistence.repositories.location_tree import (
    _stage_fields,
)


def test_own_stage_wins_over_parent() -> None:
    own_id = uuid4()
    parent_id = uuid4()
    stages = {
        own_id: SimpleNamespace(
            id=own_id,
            code="ceba",
            name="Grow-out",
            name_es="Ceba",
            applies_to_all=False,
        ),
        parent_id: SimpleNamespace(
            id=parent_id,
            code="cria",
            name="Nursery",
            name_es="Cría",
            applies_to_all=False,
        ),
    }
    parent = _stage_fields(parent_id, stages)
    own = _stage_fields(own_id, stages, parent)
    assert own.production_stage_id == own_id
    assert own.production_stage_inherited is False
    assert own.effective_production_stage_id == own_id
    assert own.production_stage_code == "ceba"


def test_null_own_inherits_parent_effective() -> None:
    parent_id = uuid4()
    stages = {
        parent_id: SimpleNamespace(
            id=parent_id,
            code="cria",
            name="Nursery",
            name_es="Cría",
            applies_to_all=False,
        ),
    }
    parent = _stage_fields(parent_id, stages)
    child = _stage_fields(None, stages, parent)
    assert child.production_stage_id is None
    assert child.production_stage_inherited is True
    assert child.effective_production_stage_id == parent_id
    assert child.production_stage_code == "cria"


def test_null_chain_has_no_effective_stage() -> None:
    child = _stage_fields(None, {}, None)
    assert child.production_stage_id is None
    assert child.production_stage_inherited is False
    assert child.effective_production_stage_id is None
