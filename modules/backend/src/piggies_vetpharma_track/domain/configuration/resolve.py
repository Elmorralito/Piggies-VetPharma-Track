"""Resolve one configurable setting for a subject, narrowest override first.

A setting has a system default, an optional tenant value, and optional overrides
at a site, an item class, or a single item. The narrowest level that has a value
wins, in this order: item, item class, site, tenant, system. The result carries
its provenance so a screen can say where a number came from instead of hiding it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

LEVEL_ITEM = "item"
LEVEL_ITEM_CLASS = "item_class"
LEVEL_SITE = "site"
LEVEL_TENANT = "tenant"
LEVEL_SYSTEM = "system"

# Narrowest first.
LEVEL_ORDER: tuple[str, ...] = (LEVEL_ITEM, LEVEL_ITEM_CLASS, LEVEL_SITE, LEVEL_TENANT, LEVEL_SYSTEM)
OVERRIDE_LEVELS: frozenset[str] = frozenset({LEVEL_ITEM, LEVEL_ITEM_CLASS, LEVEL_SITE})


@dataclass(frozen=True, slots=True)
class SettingOverride:
    """A stored override. ``subject`` is the item id, item-class code, or site id as text."""

    key: str
    level: str
    subject: str
    value: object

    def __post_init__(self) -> None:
        if self.level not in OVERRIDE_LEVELS:
            msg = f"Override level must be one of {sorted(OVERRIDE_LEVELS)}, got {self.level!r}"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class ResolvedSetting:
    """The winning value and where it came from."""

    key: str
    value: object
    level: str
    subject: str | None = None


def resolve_setting(  # pylint: disable=too-many-arguments
    key: str,
    *,
    system_default: object,
    tenant_value: object | None = None,
    overrides: Iterable[SettingOverride] = (),
    item_id: UUID | None = None,
    item_class: str | None = None,
    site_id: UUID | None = None,
) -> ResolvedSetting:
    """Return the narrowest value of ``key`` for the given subject.

    ``None`` is never a value: an unset tenant value falls through to the system
    default. Overrides for other keys or other subjects are ignored.
    """
    subjects = {
        LEVEL_ITEM: None if item_id is None else str(item_id),
        LEVEL_ITEM_CLASS: item_class,
        LEVEL_SITE: None if site_id is None else str(site_id),
    }
    mine = [override for override in overrides if override.key == key and override.value is not None]
    for level in (LEVEL_ITEM, LEVEL_ITEM_CLASS, LEVEL_SITE):
        subject = subjects[level]
        if subject is None:
            continue
        for override in mine:
            if override.level == level and override.subject == subject:
                return ResolvedSetting(key=key, value=override.value, level=level, subject=subject)
    if tenant_value is not None:
        return ResolvedSetting(key=key, value=tenant_value, level=LEVEL_TENANT)
    return ResolvedSetting(key=key, value=system_default, level=LEVEL_SYSTEM)
