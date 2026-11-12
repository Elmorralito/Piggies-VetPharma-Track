"""Shared read parameters for Insights: date range, grouping, and how filters meet scope.

A caller's *scope* is what they may read. Their *filters* are what they asked to
see. The effective filter is always the intersection, so a filter can narrow a
view but never widen it. An explicit site outside the scope is refused instead
of silently returning nothing, so a wrong link is visible.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from piggies_vetpharma_track.domain.insights.errors import InsightsRangeTooLargeError, InsightsScopeForbiddenError
from piggies_vetpharma_track.domain.insights.scope import ResolvedScope

GROUP_BY_NONE = "none"
GROUP_BY_VALUES: tuple[str, ...] = (GROUP_BY_NONE, "site", "barn", "stage", "item", "item_class", "supplier")
BUCKETS: tuple[str, ...] = ("day", "week", "month", "quarter", "year")


@dataclass(frozen=True, slots=True)
class DateRange:
    """Inclusive site-local dates."""

    start: date
    end: date

    @property
    def days(self) -> int:
        """Number of calendar days in the range."""
        return (self.end - self.start).days + 1

    def previous(self) -> DateRange:
        """The equal-length range that ends the day before this one starts."""
        end = self.start - timedelta(days=1)
        return DateRange(start=end - timedelta(days=self.days - 1), end=end)


def resolve_range(
    *,
    start: date | None,
    end: date | None,
    today: date,
    default_days: int,
    max_days: int,
) -> DateRange:
    """Pick the range to read. Raises ``ValueError`` for a half-open, reversed, or oversized range."""
    if (start is None) != (end is None):
        raise ValueError("choose both a start and an end date, or neither")
    if start is None or end is None:
        end = today
        start = today - timedelta(days=default_days - 1)
    if end < start:
        raise ValueError("the end date is before the start date")
    resolved = DateRange(start=start, end=end)
    if resolved.days > max_days:
        raise InsightsRangeTooLargeError(
            f"the range is {resolved.days} days; the limit is {max_days}",
            details={"days": resolved.days, "max_days": max_days},
        )
    return resolved


def check_group_by(group_by: str, *, allowed: tuple[str, ...] = GROUP_BY_VALUES) -> str:
    """Return ``group_by`` when this read supports it."""
    if group_by not in allowed:
        raise ValueError(f"group_by must be one of {', '.join(allowed)}")
    return group_by


def check_bucket(bucket: str | None) -> str | None:
    """Return ``bucket`` when it is a known time bucket."""
    if bucket is not None and bucket not in BUCKETS:
        raise ValueError(f"bucket must be one of {', '.join(BUCKETS)}")
    return bucket


@dataclass(frozen=True, slots=True)
class InsightsFilters:  # pylint: disable=too-many-instance-attributes
    """What the caller asked to see. Empty means that dimension is not narrowed."""

    site_ids: frozenset[UUID] = frozenset()
    barn_ids: frozenset[UUID] = frozenset()
    item_ids: frozenset[UUID] = frozenset()
    item_classes: frozenset[str] = frozenset()
    reference_product_ids: frozenset[UUID] = frozenset()
    supplier_ids: frozenset[UUID] = frozenset()
    stage_ids: frozenset[UUID] = frozenset()
    currency: str | None = None


@dataclass(frozen=True, slots=True)
class FactFilter:  # pylint: disable=too-many-instance-attributes
    """The effective, already-scoped filter a query adapter applies. ``None`` means unrestricted."""

    site_ids: tuple[UUID, ...] | None = None
    barn_ids: tuple[UUID, ...] | None = None
    item_ids: tuple[UUID, ...] | None = None
    item_classes: tuple[str, ...] | None = None
    reference_product_ids: tuple[UUID, ...] | None = None
    supplier_ids: tuple[UUID, ...] | None = None
    stage_ids: tuple[UUID, ...] | None = None
    currency: str | None = None


def _meet[T](allowed: frozenset[T] | tuple[T, ...] | None, asked: frozenset[T]) -> tuple[T, ...] | None:
    """Intersect a scope dimension with the requested values. ``None`` stays unrestricted."""
    if allowed is None:
        return tuple(sorted(asked, key=str)) if asked else None
    if not asked:
        return tuple(sorted(allowed, key=str))
    return tuple(sorted(asked.intersection(allowed), key=str))


def effective_filter(scope: ResolvedScope, filters: InsightsFilters) -> FactFilter | None:
    """Intersect ``scope`` with ``filters``. ``None`` means nothing is readable.

    Raises ``InsightsScopeForbiddenError`` when a requested site is outside the scope.
    """
    if scope.is_empty:
        return None
    outside = sorted(str(site) for site in filters.site_ids if not scope.allows_site(site))
    if outside:
        raise InsightsScopeForbiddenError(
            message="No access to Insights for this farm/site",
            details={"site_id": outside[0]},
        )
    currency = filters.currency.strip().upper() if filters.currency and filters.currency.strip() else None
    effective = FactFilter(
        site_ids=_meet(scope.site_ids, filters.site_ids),
        barn_ids=_meet(scope.barn_ids, filters.barn_ids),
        item_ids=_meet(scope.item_ids, filters.item_ids),
        item_classes=_meet(scope.item_classes, filters.item_classes),
        reference_product_ids=_meet(scope.reference_product_ids, filters.reference_product_ids),
        supplier_ids=_meet(scope.supplier_ids, filters.supplier_ids),
        stage_ids=_meet(scope.production_stage_ids, filters.stage_ids),
        currency=currency,
    )
    narrowed = (
        effective.site_ids,
        effective.barn_ids,
        effective.item_ids,
        effective.item_classes,
        effective.reference_product_ids,
        effective.supplier_ids,
        effective.stage_ids,
    )
    return None if any(values is not None and not values for values in narrowed) else effective
