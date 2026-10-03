"""Unit tests for created:/deleted: date filter parsing."""

from __future__ import annotations

from datetime import UTC, datetime

from piggies_vetpharma_track.domain.search.filters import (
    DateBound,
    DeletedPresence,
    parse_date_filter_token,
)


def test_parse_created_gte_date_only() -> None:
    bound = parse_date_filter_token("created:>=2024-01-15")
    assert isinstance(bound, DateBound)
    assert bound.field == "created_at"
    assert bound.op == ">="
    assert bound.instant == datetime(2024, 1, 15, tzinfo=UTC)


def test_parse_created_lte_expands_to_end_of_day() -> None:
    bound = parse_date_filter_token("created_at<=2024-01-15")
    assert isinstance(bound, DateBound)
    assert bound.op == "<="
    assert bound.instant == datetime(2024, 1, 15, 23, 59, 59, 999999, tzinfo=UTC)


def test_parse_deleted_presence() -> None:
    assert parse_date_filter_token("deleted:true") == DeletedPresence(want_deleted=True)
    assert parse_date_filter_token("deleted:false") == DeletedPresence(want_deleted=False)
    assert parse_date_filter_token("deleted:null") == DeletedPresence(want_deleted=False)


def test_parse_datetime_with_z() -> None:
    bound = parse_date_filter_token("deleted_at:>2024-03-01T12:30:00Z")
    assert isinstance(bound, DateBound)
    assert bound.op == ">"
    assert bound.instant == datetime(2024, 3, 1, 12, 30, 0, tzinfo=UTC)


def test_invalid_date_returns_none() -> None:
    assert parse_date_filter_token("created:>=not-a-date") is None
    assert parse_date_filter_token("foo:>=2024-01-01") is None
