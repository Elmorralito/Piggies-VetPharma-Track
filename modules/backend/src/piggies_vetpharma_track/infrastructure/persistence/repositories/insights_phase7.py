"""SQLAlchemy adapter for saved views and append-only FX quotes."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.insights_phase7 import (
    StoredFxPolicy,
    StoredFxRate,
    StoredSavedView,
)
from piggies_vetpharma_track.domain.insights.errors import (
    InsightsConfigInvalidError,
    InsightsConfigNotFoundError,
    StaleInsightsConfigError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.insights import (
    FxRate,
    InsightsFxPolicy,
    InsightsSavedView,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox

_VIEW = "insights_saved_view"
_POLICY = "insights_fx_policy"
_RATE = "fx_rate"


def _view(row: InsightsSavedView) -> StoredSavedView:
    params = row.params if isinstance(row.params, dict) else {}
    return StoredSavedView(
        id=row.id,
        owner_user_id=row.owner_user_id,
        name=row.name,
        route=row.route,
        params=dict(params),
        is_default=row.is_default,
        shared_with_tenant=row.shared_with_tenant,
        version=row.version,
    )


def _clear_default(session: Session, *, tenant_id: UUID, owner_user_id: UUID, route: str, keep: UUID | None) -> None:
    stmt = select(InsightsSavedView).where(
        InsightsSavedView.tenant_id == tenant_id,
        InsightsSavedView.owner_user_id == owner_user_id,
        InsightsSavedView.route == route,
        InsightsSavedView.is_default.is_(True),
    )
    for row in session.scalars(stmt).all():
        if keep is None or row.id != keep:
            row.is_default = False


class SqlAlchemyInsightsPhase7Repository:
    """Reads and writes Phase 7 inputs inside the caller's tenant session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_views(self, *, tenant_id: UUID, user_id: UUID) -> tuple[StoredSavedView, ...]:
        stmt = (
            select(InsightsSavedView)
            .where(
                InsightsSavedView.tenant_id == tenant_id,
                or_(
                    InsightsSavedView.owner_user_id == user_id,
                    InsightsSavedView.shared_with_tenant.is_(True),
                ),
            )
            .order_by(InsightsSavedView.name)
        )
        return tuple(_view(row) for row in self._session.scalars(stmt).all())

    def get_view(self, *, tenant_id: UUID, view_id: UUID) -> StoredSavedView | None:
        row = self._session.get(InsightsSavedView, (tenant_id, view_id))
        return None if row is None else _view(row)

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
        stmt = select(InsightsSavedView).where(
            InsightsSavedView.tenant_id == tenant_id,
            InsightsSavedView.owner_user_id == owner_user_id,
            InsightsSavedView.name == name,
        )
        row = self._session.scalars(stmt).one_or_none()
        if row is None:
            row = InsightsSavedView(
                tenant_id=tenant_id,
                owner_user_id=owner_user_id,
                name=name,
                route=route,
                params=params,
                is_default=False,
                shared_with_tenant=shared_with_tenant,
                version=1,
            )
            self._session.add(row)
            action = "created"
            before: dict[str, Any] | None = None
        else:
            before = {"route": row.route, "params": row.params, "shared_with_tenant": row.shared_with_tenant}
            row.route = route
            row.params = params
            row.shared_with_tenant = shared_with_tenant
            row.version += 1
            row.updated_at = datetime.now(UTC)
            action = "updated"
        if is_default:
            self._session.flush()
            _clear_default(self._session, tenant_id=tenant_id, owner_user_id=owner_user_id, route=route, keep=row.id)
            row.is_default = True
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise InsightsConfigInvalidError("A saved view with this name already exists") from exc
        self._session.refresh(row)
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="configuration.changed",
            aggregate_type=_VIEW,
            aggregate_id=row.id,
            payload={
                "action": action,
                "actor_user_id": str(owner_user_id),
                "name": name,
                "before": before,
                "after": {"route": route, "shared_with_tenant": shared_with_tenant},
            },
        )
        return _view(row)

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
        row = self._session.get(InsightsSavedView, (tenant_id, view_id))
        if row is None or row.owner_user_id != owner_user_id:
            raise InsightsConfigNotFoundError("Saved view not found", details={"id": str(view_id)})
        if row.version != expected_version:
            raise StaleInsightsConfigError(
                "This saved view changed; reload it", details={"current_version": row.version}
            )
        before = {"name": row.name, "route": row.route, "shared_with_tenant": row.shared_with_tenant}
        row.name = name
        row.route = route
        row.params = params
        row.shared_with_tenant = shared_with_tenant
        row.version += 1
        row.updated_at = datetime.now(UTC)
        if is_default:
            _clear_default(self._session, tenant_id=tenant_id, owner_user_id=owner_user_id, route=route, keep=row.id)
            row.is_default = True
        elif row.is_default and not is_default:
            row.is_default = False
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise InsightsConfigInvalidError("A saved view with this name already exists") from exc
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="configuration.changed",
            aggregate_type=_VIEW,
            aggregate_id=row.id,
            payload={
                "action": "updated",
                "actor_user_id": str(owner_user_id),
                "before": before,
                "after": {"name": name},
            },
        )
        return _view(row)

    def delete_view(self, *, tenant_id: UUID, view_id: UUID, owner_user_id: UUID, expected_version: int) -> None:
        row = self._session.get(InsightsSavedView, (tenant_id, view_id))
        if row is None or row.owner_user_id != owner_user_id:
            raise InsightsConfigNotFoundError("Saved view not found", details={"id": str(view_id)})
        if row.version != expected_version:
            raise StaleInsightsConfigError(
                "This saved view changed; reload it", details={"current_version": row.version}
            )
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="configuration.changed",
            aggregate_type=_VIEW,
            aggregate_id=row.id,
            payload={"action": "deleted", "actor_user_id": str(owner_user_id), "name": row.name},
        )
        self._session.delete(row)
        self._session.flush()

    def get_policy(self, *, tenant_id: UUID) -> StoredFxPolicy:
        row = self._session.get(InsightsFxPolicy, tenant_id)
        if row is None:
            return StoredFxPolicy(reporting_currency=None, version=0)
        return StoredFxPolicy(reporting_currency=row.reporting_currency, version=row.version)

    def save_policy(
        self,
        *,
        tenant_id: UUID,
        reporting_currency: str | None,
        actor_id: UUID,
        expected_version: int,
    ) -> StoredFxPolicy:
        row = self._session.get(InsightsFxPolicy, tenant_id)
        if row is None:
            if expected_version != 0:
                raise StaleInsightsConfigError("Reload the reporting currency before changing it")
            row = InsightsFxPolicy(
                tenant_id=tenant_id,
                reporting_currency=reporting_currency,
                version=1,
                updated_by_user_id=actor_id,
            )
            self._session.add(row)
            before = None
        else:
            if row.version != expected_version:
                raise StaleInsightsConfigError(
                    "The reporting currency changed; reload it", details={"current_version": row.version}
                )
            before = row.reporting_currency
            row.reporting_currency = reporting_currency
            row.version += 1
            row.updated_by_user_id = actor_id
            row.updated_at = datetime.now(UTC)
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="configuration.changed",
            aggregate_type=_POLICY,
            aggregate_id=tenant_id,
            payload={
                "action": "updated",
                "actor_user_id": str(actor_id),
                "before": before,
                "after": reporting_currency,
            },
        )
        return StoredFxPolicy(reporting_currency=row.reporting_currency, version=row.version)

    def list_rates(self, *, tenant_id: UUID, to_currency: str | None = None) -> tuple[StoredFxRate, ...]:
        stmt = select(FxRate).where(FxRate.tenant_id == tenant_id)
        if to_currency is not None:
            stmt = stmt.where(FxRate.to_currency == to_currency)
        stmt = stmt.order_by(FxRate.effective_on, FxRate.created_at)
        return tuple(
            StoredFxRate(
                id=row.id,
                from_currency=row.from_currency,
                to_currency=row.to_currency,
                rate=row.rate,
                effective_on=row.effective_on,
                created_at=row.created_at,
            )
            for row in self._session.scalars(stmt).all()
        )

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
        row = FxRate(
            tenant_id=tenant_id,
            from_currency=from_currency,
            to_currency=to_currency,
            rate=rate,
            effective_on=effective_on,
            created_by_user_id=actor_id,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="configuration.changed",
            aggregate_type=_RATE,
            aggregate_id=row.id,
            payload={
                "action": "created",
                "actor_user_id": str(actor_id),
                "from_currency": from_currency,
                "to_currency": to_currency,
                "rate": str(rate),
                "effective_on": effective_on.isoformat(),
            },
        )
        return StoredFxRate(
            id=row.id,
            from_currency=row.from_currency,
            to_currency=row.to_currency,
            rate=row.rate,
            effective_on=row.effective_on,
            created_at=row.created_at,
        )
