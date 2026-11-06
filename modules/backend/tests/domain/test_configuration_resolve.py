"""Layered setting resolution: narrowest value wins and says where it came from."""

from __future__ import annotations

import uuid

import pytest

from piggies_vetpharma_track.domain.configuration import (
    LEVEL_ITEM,
    LEVEL_ITEM_CLASS,
    LEVEL_SITE,
    LEVEL_SYSTEM,
    LEVEL_TENANT,
    SettingOverride,
    resolve_setting,
)

KEY = "days_of_cover.min_days"
SITE, OTHER_SITE, ITEM = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def test_the_narrowest_value_wins_in_the_documented_order() -> None:
    nothing_set = resolve_setting(KEY, system_default=14)
    assert (nothing_set.value, nothing_set.level, nothing_set.subject) == (14, LEVEL_SYSTEM, None)
    tenant = resolve_setting(KEY, system_default=14, tenant_value=21)
    assert (tenant.value, tenant.level) == (21, LEVEL_TENANT)
    assert resolve_setting(KEY, system_default=14, tenant_value=0).value == 0  # zero is a real value

    overrides = [
        SettingOverride(KEY, LEVEL_SITE, str(SITE), 30),
        SettingOverride(KEY, LEVEL_ITEM_CLASS, "feed", 40),
        SettingOverride(KEY, LEVEL_ITEM, str(ITEM), 50),
    ]
    common = {"system_default": 14, "tenant_value": 21, "overrides": overrides}
    both = resolve_setting(KEY, item_id=ITEM, item_class="feed", site_id=SITE, **common)
    assert (both.value, both.level, both.subject) == (50, LEVEL_ITEM, str(ITEM))
    no_item = resolve_setting(KEY, item_class="feed", site_id=SITE, **common)
    assert (no_item.value, no_item.level) == (40, LEVEL_ITEM_CLASS)
    only_site = resolve_setting(KEY, site_id=SITE, **common)
    assert (only_site.value, only_site.level) == (30, LEVEL_SITE)
    unscoped = resolve_setting(KEY, **common)
    assert (unscoped.value, unscoped.level) == (21, LEVEL_TENANT)


def test_overrides_that_do_not_apply_never_mask_a_wider_value() -> None:
    elsewhere = [
        SettingOverride(KEY, LEVEL_SITE, str(OTHER_SITE), 99),
        SettingOverride("waste.threshold", LEVEL_SITE, str(SITE), 77),
    ]
    resolved = resolve_setting(KEY, system_default=14, overrides=elsewhere, site_id=SITE)
    assert (resolved.value, resolved.level) == (14, LEVEL_SYSTEM)

    unset = [SettingOverride(KEY, LEVEL_SITE, str(SITE), None)]
    resolved = resolve_setting(KEY, system_default=14, tenant_value=21, overrides=unset, site_id=SITE)
    assert (resolved.value, resolved.level) == (21, LEVEL_TENANT)

    with pytest.raises(ValueError, match="level"):  # the tenant level is a column, not an override
        SettingOverride(KEY, LEVEL_TENANT, "x", 1)
