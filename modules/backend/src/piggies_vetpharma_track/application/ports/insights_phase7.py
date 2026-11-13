"""Saved views, FX quotes, and the configuration template file."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class StoredSavedView:  # pylint: disable=too-many-instance-attributes
    """One named Insights filter set."""

    id: UUID
    owner_user_id: UUID
    name: str
    route: str
    params: dict[str, Any]
    is_default: bool
    shared_with_tenant: bool
    version: int


@dataclass(frozen=True, slots=True)
class StoredFxPolicy:
    """The reporting currency, or none when the row is absent."""

    reporting_currency: str | None
    version: int


@dataclass(frozen=True, slots=True)
class StoredFxRate:
    """One append-only quote."""

    id: UUID
    from_currency: str
    to_currency: str
    rate: Decimal
    effective_on: date
    created_at: datetime


class InsightsPhase7Repository(Protocol):
    """Persistence for the optional Phase 7 inputs. KPI values are not stored here."""

    def list_views(self, *, tenant_id: UUID, user_id: UUID) -> tuple[StoredSavedView, ...]:
        """Views the caller owns, plus views shared with the tenant."""

    def get_view(self, *, tenant_id: UUID, view_id: UUID) -> StoredSavedView | None:
        """One view, or none."""

    def save_view(
        self,
        *,
        tenant_id: UUID,
        owner_user_id: UUID,
        name: str,
        route: str,
        params: dict[str, Any],
        is_default: bool,
        shared_with_tenant: bool,
    ) -> StoredSavedView:
        """Create a view, or replace the caller's view of the same name."""

    def update_view(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        view_id: UUID,
        owner_user_id: UUID,
        name: str,
        route: str,
        params: dict[str, Any],
        is_default: bool,
        shared_with_tenant: bool,
        expected_version: int,
    ) -> StoredSavedView:
        """Replace a view the caller owns, at ``expected_version``."""

    def delete_view(self, *, tenant_id: UUID, view_id: UUID, owner_user_id: UUID, expected_version: int) -> None:
        """Remove a view the caller owns."""

    def get_policy(self, *, tenant_id: UUID) -> StoredFxPolicy:
        """The reporting currency. Version 0 means no row yet."""

    def save_policy(
        self,
        *,
        tenant_id: UUID,
        reporting_currency: str | None,
        actor_id: UUID,
        expected_version: int,
    ) -> StoredFxPolicy:
        """Set or clear the reporting currency at ``expected_version``."""

    def list_rates(self, *, tenant_id: UUID, to_currency: str | None = None) -> tuple[StoredFxRate, ...]:
        """Quotes oldest first. ``to_currency`` keeps only rates into that currency."""

    def append_rate(
        self,
        *,
        tenant_id: UUID,
        from_currency: str,
        to_currency: str,
        rate: Decimal,
        effective_on: date,
        actor_id: UUID,
    ) -> StoredFxRate:
        """Insert a quote. Existing quotes stay as written."""
