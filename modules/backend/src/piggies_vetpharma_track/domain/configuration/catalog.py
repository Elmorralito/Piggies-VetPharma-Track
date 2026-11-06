"""Catalog of Insights settings: key, system default, valid range, and where it may be overridden.

The catalog is the one place that knows what a setting may hold. The readers
resolve a value through ``resolve_setting``; the admin API validates a write
with ``validate_value``. A key that is not here cannot be stored.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from piggies_vetpharma_track.domain.catalog import ITEM_CLASSES
from piggies_vetpharma_track.domain.configuration.resolve import (
    LEVEL_ITEM,
    LEVEL_ITEM_CLASS,
    LEVEL_SITE,
    LEVEL_TENANT,
    ResolvedSetting,
    SettingOverride,
    resolve_setting,
)
from piggies_vetpharma_track.domain.consumption_tracking.window import (
    MAX_LOOKBACK_PERIODS,
    MIN_LOOKBACK_PERIODS,
    TOLERANCE_MODE_PERCENT,
    TOLERANCE_MODES,
)

KIND_INT = "int"
KIND_DECIMAL = "decimal"
KIND_BOOL = "bool"
KIND_INT_LIST = "int_list"
KIND_CHOICE = "choice"
KIND_CHOICE_SET = "choice_set"

COVER_BASIS_TRAILING_DAYS = "trailing_days"
COVER_BASIS_TRACKING_WINDOW = "tracking_window"
COVER_BASIS_STOCK_POLICY = "stock_policy"
COVER_BASES: tuple[str, ...] = (COVER_BASIS_TRAILING_DAYS, COVER_BASIS_TRACKING_WINDOW, COVER_BASIS_STOCK_POLICY)
TRACKING_METRICS: tuple[str, ...] = ("ordered", "received", "consumed")

_ALL_LEVELS: frozenset[str] = frozenset({LEVEL_ITEM, LEVEL_ITEM_CLASS, LEVEL_SITE})
_PRODUCT_LEVELS: frozenset[str] = frozenset({LEVEL_ITEM, LEVEL_ITEM_CLASS})
_NO_LEVELS: frozenset[str] = frozenset()

MAX_LIST_LENGTH = 5


@dataclass(frozen=True, slots=True)
class SettingSpec:  # pylint: disable=too-many-instance-attributes
    """One configurable setting."""

    key: str
    group: str
    default: object
    kind: str
    minimum: Decimal | None = None
    maximum: Decimal | None = None
    override_levels: frozenset[str] = _NO_LEVELS
    description: str = ""
    choices: tuple[str, ...] = ()
    # The tenant-wide value lives in the tenant settings row (``PATCH /v1/tenant/settings``),
    # so only narrower overrides are stored in the catalog's override table.
    tenant_managed: bool = False


def _spec(key: str, group: str, default: object, kind: str, **kwargs: object) -> SettingSpec:
    return SettingSpec(key=key, group=group, default=default, kind=kind, **kwargs)  # type: ignore[arg-type]


SETTINGS: dict[str, SettingSpec] = {
    spec.key: spec
    for spec in (
        _spec("insights_module_enabled", "modules", True, KIND_BOOL, description="Show Insights to this tenant."),
        _spec("insights_cost_enabled", "modules", True, KIND_BOOL, description="Tenant-wide switch for money figures."),
        _spec(
            "tracking_lookback_periods",
            "balance",
            3,
            KIND_INT,
            minimum=Decimal(MIN_LOOKBACK_PERIODS),
            maximum=Decimal(MAX_LOOKBACK_PERIODS),
            override_levels=_ALL_LEVELS,
            tenant_managed=True,
            description="Closed periods averaged into the balance baseline.",
        ),
        _spec(
            "tracking_tolerance_mode",
            "balance",
            TOLERANCE_MODE_PERCENT,
            KIND_CHOICE,
            choices=tuple(sorted(TOLERANCE_MODES)),
            override_levels=_ALL_LEVELS,
            tenant_managed=True,
            description="Band width as a percentage of the baseline or as standard deviations.",
        ),
        _spec(
            "tracking_tolerance_value",
            "balance",
            Decimal(25),
            KIND_DECIMAL,
            minimum=Decimal(0),
            maximum=Decimal(1000),
            override_levels=_ALL_LEVELS,
            tenant_managed=True,
            description="Band half-width: percent of the baseline, or number of standard deviations.",
        ),
        _spec(
            "tracking_metrics_alerting",
            "balance",
            TRACKING_METRICS,
            KIND_CHOICE_SET,
            choices=TRACKING_METRICS,
            override_levels=_ALL_LEVELS,
            description="Metrics that raise balance alerts. A silenced metric is still shown.",
        ),
        _spec(
            "cover_demand_basis",
            "cover",
            COVER_BASIS_TRAILING_DAYS,
            KIND_CHOICE,
            choices=COVER_BASES,
            override_levels=_ALL_LEVELS,
            description="Where average daily demand comes from. A missing stock policy falls back to trailing days.",
        ),
        _spec(
            "cover_use_policy_lead_time",
            "cover",
            True,
            KIND_BOOL,
            override_levels=_ALL_LEVELS,
            description="With a stock policy, the at-risk limit becomes lead time plus safety stock in days.",
        ),
        _spec(
            "cover_trailing_days",
            "cover",
            30,
            KIND_INT,
            minimum=Decimal(7),
            maximum=Decimal(365),
            override_levels=_ALL_LEVELS,
            description="Days of consumption that set the average daily demand.",
        ),
        _spec(
            "cover_min_days",
            "cover",
            14,
            KIND_INT,
            minimum=Decimal(0),
            maximum=Decimal(365),
            override_levels=_ALL_LEVELS,
            description="Below this many days of cover, stock is at risk.",
        ),
        _spec(
            "cover_max_days",
            "cover",
            90,
            KIND_INT,
            minimum=Decimal(1),
            maximum=Decimal(730),
            override_levels=_ALL_LEVELS,
            description="Above this many days of cover, stock is in excess.",
        ),
        _spec(
            "waste_rate_target_pct",
            "waste",
            Decimal(3),
            KIND_DECIMAL,
            minimum=Decimal(0),
            maximum=Decimal(100),
            override_levels=_ALL_LEVELS,
            description="Waste above this share of use is flagged.",
        ),
        _spec(
            "waste_rate_min_cost",
            "waste",
            Decimal(0),
            KIND_DECIMAL,
            minimum=Decimal(0),
            description="The waste rate is hidden when use plus waste is below this amount.",
        ),
        _spec(
            "ppv_tolerance_pct",
            "price",
            Decimal(2),
            KIND_DECIMAL,
            minimum=Decimal(0),
            maximum=Decimal(100),
            override_levels=_ALL_LEVELS,
            description="Price differences inside this percentage are not flagged.",
        ),
        _spec(
            "expiry_buckets_days",
            "expiry",
            (30, 60, 90),
            KIND_INT_LIST,
            minimum=Decimal(1),
            maximum=Decimal(730),
            override_levels=_PRODUCT_LEVELS,
            description="Days-to-expiry boundaries, ascending.",
        ),
        _spec(
            "insights_default_range_days",
            "ranges",
            90,
            KIND_INT,
            minimum=Decimal(1),
            maximum=Decimal(3660),
            description="Days shown when no range is given.",
        ),
        _spec(
            "insights_max_range_days",
            "ranges",
            731,
            KIND_INT,
            minimum=Decimal(1),
            maximum=Decimal(3660),
            description="Longest range a read may cover. Protects query cost.",
        ),
    )
}


def _number(spec: SettingSpec, value: object) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{spec.key} must be a number")
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"{spec.key} must be a number") from exc
    if not number.is_finite():
        raise ValueError(f"{spec.key} must be a finite number")
    if spec.minimum is not None and number < spec.minimum:
        raise ValueError(f"{spec.key} must be at least {spec.minimum}")
    if spec.maximum is not None and number > spec.maximum:
        raise ValueError(f"{spec.key} must be at most {spec.maximum}")
    return number


def _choice_set(spec: SettingSpec, value: object) -> tuple[str, ...]:
    """Distinct known choices in catalog order. Empty is allowed: it silences every choice."""
    if not isinstance(value, (list, tuple)) or not all(isinstance(entry, str) for entry in value):
        raise ValueError(f"{spec.key} must be a list of {', '.join(spec.choices)}")
    unknown = sorted(set(value) - set(spec.choices))
    if unknown:
        raise ValueError(f"{spec.key} does not know {', '.join(unknown)}")
    return tuple(choice for choice in spec.choices if choice in value)


def validate_value(key: str, value: object) -> object:
    """Return ``value`` normalised for ``key``, or raise ``ValueError`` when it is not allowed."""
    spec = SETTINGS.get(key)
    if spec is None:
        raise ValueError(f"unknown setting: {key}")
    if spec.kind == KIND_BOOL:
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false")
        return value
    if spec.kind == KIND_INT:
        number = _number(spec, value)
        if number != number.to_integral_value():
            raise ValueError(f"{key} must be a whole number")
        return int(number)
    if spec.kind == KIND_DECIMAL:
        return _number(spec, value)
    if spec.kind == KIND_CHOICE:
        if not isinstance(value, str) or value not in spec.choices:
            raise ValueError(f"{key} must be one of {', '.join(spec.choices)}")
        return value
    if spec.kind == KIND_CHOICE_SET:
        return _choice_set(spec, value)
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError(f"{key} must be a non-empty list")
    if len(value) > MAX_LIST_LENGTH:
        raise ValueError(f"{key} takes at most {MAX_LIST_LENGTH} values")
    items = tuple(int(_number(spec, entry)) for entry in value)
    if any(later <= earlier for earlier, later in zip(items, items[1:], strict=False)):
        raise ValueError(f"{key} must be strictly ascending")
    return items


TENANT_SUBJECT = "tenant"


def validate_override_level(key: str, level: str) -> None:
    """Raise ``ValueError`` when ``key`` may not be set at ``level``.

    The tenant level is allowed unless the tenant settings row owns that value.
    """
    spec = SETTINGS.get(key)
    if spec is None:
        raise ValueError(f"unknown setting: {key}")
    if level == LEVEL_TENANT:
        if spec.tenant_managed:
            raise ValueError(f"{key} is set tenant-wide in the tenant settings")
        return
    if level not in spec.override_levels:
        allowed = ", ".join(sorted(spec.override_levels)) or "none"
        raise ValueError(f"{key} cannot be overridden by {level}; allowed: {allowed}")


def validate_subject(level: str, subject: str) -> str:
    """Return the canonical subject text for ``level``, or raise ``ValueError``.

    A site or item subject is a UUID, an item-class subject is one of the known classes,
    and the tenant level has the single subject ``tenant``.
    """
    text = subject.strip()
    if level == LEVEL_TENANT:
        if text not in ("", TENANT_SUBJECT):
            raise ValueError("a tenant-level value has no subject")
        return TENANT_SUBJECT
    if level == LEVEL_ITEM_CLASS:
        if text not in ITEM_CLASSES:
            raise ValueError(f"unknown item class: {text or '(empty)'}")
        return text
    if level in (LEVEL_SITE, LEVEL_ITEM):
        try:
            return str(UUID(text))
        except ValueError as exc:
            raise ValueError(f"a {level} subject must be an id") from exc
    raise ValueError(f"unknown level: {level}")


def usable_tenant_values(values: Mapping[str, object]) -> dict[str, object]:
    """Drop stored tenant values the catalog no longer accepts, like ``usable_overrides`` does."""
    kept: dict[str, object] = {}
    for key, value in values.items():
        if value is None:
            continue
        try:
            kept[key] = validate_value(key, value)
        except ValueError:
            continue
    return kept


class EffectiveSettings:
    """Resolve catalog settings for a subject: narrowest override, then tenant value, then system default."""

    def __init__(
        self,
        overrides: Iterable[SettingOverride] = (),
        tenant_values: Mapping[str, object] | None = None,
    ) -> None:
        self._overrides = usable_overrides(overrides)
        self._tenant_values = usable_tenant_values(tenant_values or {})

    def resolve(
        self,
        key: str,
        *,
        item_id: UUID | None = None,
        item_class: str | None = None,
        site_id: UUID | None = None,
    ) -> ResolvedSetting:
        """The winning value of ``key`` for the subject, with the level that supplied it."""
        spec = SETTINGS[key]
        return resolve_setting(
            key,
            system_default=spec.default,
            tenant_value=self._tenant_values.get(key),
            overrides=self._overrides,
            item_id=item_id,
            item_class=item_class,
            site_id=site_id,
        )

    def value(
        self,
        key: str,
        *,
        item_id: UUID | None = None,
        item_class: str | None = None,
        site_id: UUID | None = None,
    ) -> Any:
        """Just the value. Use ``resolve`` when the provenance matters."""
        return self.resolve(key, item_id=item_id, item_class=item_class, site_id=site_id).value

    def distinct_values(self, key: str) -> frozenset[object]:
        """Every value ``key`` can take: the default (or tenant value) and each override."""
        base = self._tenant_values.get(key, SETTINGS[key].default)
        return frozenset({base, *(override.value for override in self._overrides if override.key == key)})


def usable_overrides(overrides: Iterable[SettingOverride]) -> tuple[SettingOverride, ...]:
    """Drop stored overrides the catalog no longer allows, so a stale row can never break a read."""
    kept: list[SettingOverride] = []
    for override in overrides:
        spec = SETTINGS.get(override.key)
        if spec is None or override.level not in spec.override_levels:
            continue
        try:
            value = validate_value(override.key, override.value)
        except ValueError:
            continue
        kept.append(SettingOverride(key=override.key, level=override.level, subject=override.subject, value=value))
    return tuple(kept)
