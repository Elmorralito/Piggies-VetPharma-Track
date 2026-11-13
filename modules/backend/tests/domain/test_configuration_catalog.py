"""Settings catalog: validation, override levels, and effective-value resolution."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.configuration import (
    LEVEL_ITEM,
    LEVEL_ITEM_CLASS,
    LEVEL_SITE,
    LEVEL_SYSTEM,
    LEVEL_TENANT,
    SETTINGS,
    TENANT_SUBJECT,
    EffectiveSettings,
    SettingOverride,
    effective_expiry_scan_within_days,
    usable_overrides,
    usable_tenant_values,
    validate_override_level,
    validate_subject,
    validate_value,
)

SITE, ITEM = uuid.uuid4(), uuid.uuid4()
BAND_KEYS = ("tracking_lookback_periods", "tracking_tolerance_mode", "tracking_tolerance_value")


def _refusals(cases: Iterable[tuple[str, object, str]]) -> list[str]:
    """Every case that was accepted, or refused for another reason, so one run reports them all."""
    problems: list[str] = []
    for key, value, message in cases:
        try:
            validate_value(key, value)
        except ValueError as error:
            if message not in str(error):
                problems.append(f"{key}={value!r}: wanted {message!r}, got {error}")
        else:
            problems.append(f"{key}={value!r} was accepted")
    return problems


def test_valid_values_are_accepted_and_normalised() -> None:
    for key, spec in SETTINGS.items():
        validate_value(key, spec.default)  # a default the catalog refuses would break every read
    cases = [
        ("cover_min_days", "21", 21),
        ("waste_rate_target_pct", "2.5", Decimal("2.5")),
        ("expiry_buckets_days", [15, 30, 60], (15, 30, 60)),
        ("insights_cost_enabled", False, False),
        ("tracking_tolerance_mode", "stddev", "stddev"),
        ("cover_demand_basis", "stock_policy", "stock_policy"),
        ("tracking_metrics_alerting", ["consumed", "ordered", "consumed"], ("ordered", "consumed")),
        ("tracking_metrics_alerting", [], ()),
        ("tracking_lookback_periods", 24, 24),
        ("cover_use_policy_lead_time", False, False),
        ("fill_rate_grace_days", 14, 14),
        ("lead_time_tolerance_pct", "25", Decimal("25")),
        ("insights_default_bucket", "week", "week"),
        (
            "insights_kpi_cards",
            ["waste", "received_spend", "waste", "excess_value"],
            ("waste", "received_spend", "excess_value"),
        ),
        (
            "landing_route_by_role",
            {"director": "/insights", "approver": "/"},
            {"director": "/insights", "approver": "/"},
        ),
    ]
    assert [(key, value) for key, value, expected in cases if validate_value(key, value) != expected] == []


def test_invalid_values_are_refused_with_a_reason() -> None:
    assert not _refusals(
        [
            ("cover_min_days", -1, "at least"),
            ("cover_min_days", 366, "at most"),
            ("cover_min_days", 1.5, "whole number"),
            ("cover_min_days", "soon", "number"),
            ("cover_min_days", True, "number"),
            ("waste_rate_target_pct", 101, "at most"),
            ("insights_cost_enabled", "yes", "true or false"),
            ("expiry_buckets_days", [], "non-empty"),
            ("expiry_buckets_days", [30, 30], "ascending"),
            ("expiry_buckets_days", [90, 30], "ascending"),
            ("expiry_buckets_days", [1, 2, 3, 4, 5, 6], "at most 5"),
            ("expiry_buckets_days", [0, 30], "at least"),
            ("no_such_setting", 1, "unknown"),
            ("tracking_tolerance_mode", "sigma", "must be one of"),
            ("tracking_tolerance_mode", 1, "must be one of"),
            ("cover_demand_basis", "forecast", "must be one of"),
            ("tracking_metrics_alerting", ["sold"], "does not know"),
            ("tracking_metrics_alerting", "consumed", "must be a list"),
            ("tracking_metrics_alerting", [1], "must be a list"),
            ("tracking_lookback_periods", 25, "at most"),
            ("tracking_lookback_periods", 0, "at least"),
            ("tracking_tolerance_value", -1, "at least"),
            ("fill_rate_grace_days", 181, "at most"),
            ("lead_time_tolerance_pct", 501, "at most"),
            ("insights_default_bucket", "fortnight", "must be one of"),
            ("insights_kpi_cards", ["waste"], "3 to 6"),
            ("insights_kpi_cards", ["nope", "waste", "excess_value"], "does not know"),
            ("landing_route_by_role", {"director": "/admin"}, "must be one of"),
            ("landing_route_by_role", {"ghost": "/"}, "does not know role"),
        ]
    )


def test_override_levels_follow_the_catalog() -> None:
    validate_override_level("cover_min_days", LEVEL_SITE)
    validate_override_level("expiry_buckets_days", LEVEL_ITEM_CLASS)
    with pytest.raises(ValueError, match="cannot be overridden"):
        validate_override_level("expiry_buckets_days", LEVEL_SITE)
    with pytest.raises(ValueError, match="cannot be overridden"):
        validate_override_level("insights_cost_enabled", LEVEL_ITEM)
    with pytest.raises(ValueError, match="cannot be overridden"):
        validate_override_level("fill_rate_grace_days", LEVEL_SITE)
    with pytest.raises(ValueError, match="cannot be overridden"):
        validate_override_level("insights_default_bucket", LEVEL_ITEM)
    with pytest.raises(ValueError, match="unknown setting"):
        validate_override_level("no_such_setting", LEVEL_TENANT)

    # The tenant level is open unless Tenant settings own the value (the band settings).
    for key, spec in SETTINGS.items():
        if spec.tenant_managed:
            with pytest.raises(ValueError, match="tenant settings"):
                validate_override_level(key, LEVEL_TENANT)
        else:
            validate_override_level(key, LEVEL_TENANT)
    assert {key for key, spec in SETTINGS.items() if spec.tenant_managed} == set(BAND_KEYS)
    for key in BAND_KEYS:  # but everything below the tenant stays overridable
        for level in (LEVEL_SITE, LEVEL_ITEM_CLASS, LEVEL_ITEM):
            validate_override_level(key, level)


def test_stored_rows_the_catalog_no_longer_allows_are_dropped_not_fatal() -> None:
    kept = usable_overrides(
        [
            SettingOverride(key="cover_min_days", level=LEVEL_SITE, subject=str(SITE), value=21),
            SettingOverride(key="cover_min_days", level=LEVEL_SITE, subject=str(SITE), value=9999),
            SettingOverride(key="retired_setting", level=LEVEL_SITE, subject=str(SITE), value=1),
            SettingOverride(key="insights_cost_enabled", level=LEVEL_SITE, subject=str(SITE), value=False),
        ]
    )
    assert [(o.key, o.value) for o in kept] == [("cover_min_days", 21)]

    assert usable_tenant_values({"cover_max_days": "120", "cover_min_days": -4, "retired": 1}) == {
        "cover_max_days": 120
    }
    assert EffectiveSettings(tenant_values={"cover_max_days": 9999}).value("cover_max_days") == 90  # falls back


def test_resolution_prefers_the_narrowest_level_and_reports_it() -> None:
    settings = EffectiveSettings(
        [
            SettingOverride(key="cover_max_days", level=LEVEL_SITE, subject=str(SITE), value=60),
            SettingOverride(key="cover_max_days", level=LEVEL_ITEM_CLASS, subject="medical_product", value=45),
            SettingOverride(key="cover_max_days", level=LEVEL_ITEM, subject=str(ITEM), value=30),
        ]
    )
    assert settings.resolve("cover_max_days").level == LEVEL_SYSTEM
    assert settings.resolve("cover_max_days").value == 90
    assert settings.resolve("cover_max_days", site_id=SITE).value == 60
    assert settings.resolve("cover_max_days", site_id=SITE, item_class="medical_product").value == 45
    best = settings.resolve("cover_max_days", site_id=SITE, item_class="medical_product", item_id=ITEM)
    assert (best.value, best.level, best.subject) == (30, LEVEL_ITEM, str(ITEM))

    # A tenant value sits between the overrides and the system default.
    with_tenant = EffectiveSettings(
        [SettingOverride(key="cover_max_days", level=LEVEL_SITE, subject=str(SITE), value=60)],
        tenant_values={"cover_max_days": 120},
    )
    assert with_tenant.resolve("cover_max_days").level == LEVEL_TENANT
    assert with_tenant.value("cover_max_days") == 120
    assert with_tenant.value("cover_max_days", site_id=SITE) == 60

    # Tenant settings supply the tenant value of the band settings.
    band = EffectiveSettings(
        [SettingOverride(key="tracking_tolerance_value", level=LEVEL_SITE, subject=str(SITE), value=Decimal(40))],
        tenant_values={"tracking_tolerance_value": Decimal(10), "tracking_tolerance_mode": None},
    )
    assert band.resolve("tracking_tolerance_value", site_id=SITE).value == Decimal(40)
    tenant = band.resolve("tracking_tolerance_value", site_id=uuid.uuid4())
    assert (tenant.value, tenant.level) == (Decimal(10), LEVEL_TENANT)
    assert band.resolve("tracking_tolerance_mode").level == LEVEL_SYSTEM


def test_distinct_values_lists_every_value_a_setting_can_take() -> None:
    settings = EffectiveSettings(
        [
            SettingOverride(key="cover_trailing_days", level=LEVEL_SITE, subject=str(SITE), value=60),
            SettingOverride(key="cover_trailing_days", level=LEVEL_ITEM_CLASS, subject="supply", value=60),
        ]
    )
    assert settings.distinct_values("cover_trailing_days") == frozenset({30, 60})
    assert EffectiveSettings().distinct_values("cover_trailing_days") == frozenset({30})


def test_scan_horizon_follows_an_explicit_value_or_the_largest_bucket() -> None:
    assert effective_expiry_scan_within_days(EffectiveSettings()) == 90
    narrowed = EffectiveSettings(tenant_values={"expiry_buckets_days": (15, 30, 60)})
    assert effective_expiry_scan_within_days(narrowed) == 60
    explicit = EffectiveSettings(tenant_values={"expiry_scan_within_days": 45, "expiry_buckets_days": (15, 30, 60)})
    assert effective_expiry_scan_within_days(explicit) == 45


def test_subjects_are_checked_per_level() -> None:
    assert validate_subject(LEVEL_TENANT, "") == TENANT_SUBJECT
    assert validate_subject(LEVEL_TENANT, " tenant ") == TENANT_SUBJECT
    assert validate_subject(LEVEL_SITE, str(SITE).upper()) == str(SITE)  # canonical lower-case text
    assert validate_subject(LEVEL_ITEM, str(ITEM)) == str(ITEM)
    assert validate_subject(LEVEL_ITEM_CLASS, "supply") == "supply"
    for level, subject, message in (
        (LEVEL_TENANT, "elsewhere", "no subject"),
        (LEVEL_SITE, "north", "must be an id"),
        (LEVEL_ITEM, "", "must be an id"),
        (LEVEL_ITEM_CLASS, "gadget", "unknown item class"),
        ("planet", "x", "unknown level"),
    ):
        with pytest.raises(ValueError, match=message):
            validate_subject(level, subject)
