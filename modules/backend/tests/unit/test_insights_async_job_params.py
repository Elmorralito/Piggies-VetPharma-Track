"""Serialize InsightsReadCommand for async job params (#175)."""

from __future__ import annotations

from datetime import date
from uuid import uuid4

from piggies_vetpharma_track.application.use_cases.insights_support import (
    CoverScenario,
    InsightsReadCommand,
)
from piggies_vetpharma_track.domain.insights.query import InsightsFilters
from piggies_vetpharma_track.infrastructure.workers.insights_async_job import (
    command_from_params,
    command_to_params,
)


def test_command_params_round_trip() -> None:
    site = uuid4()
    command = InsightsReadCommand(
        filters=InsightsFilters(site_ids=frozenset({site}), currency="USD"),
        start=date(2026, 1, 1),
        end=date(2026, 1, 31),
        group_by="site",
        bucket="week",
        limit=25,
        statuses=("at_risk",),
        scenario=CoverScenario(min_days=10, max_days=40, basis="trailing_days"),
    )
    restored = command_from_params(command_to_params(command))
    assert restored.filters.site_ids == command.filters.site_ids
    assert restored.filters.currency == "USD"
    assert restored.start == command.start
    assert restored.end == command.end
    assert restored.group_by == "site"
    assert restored.bucket == "week"
    assert restored.limit == 25
    assert restored.statuses == ("at_risk",)
    assert restored.scenario.min_days == 10
    assert restored.scenario.max_days == 40
    assert restored.scenario.basis == "trailing_days"
