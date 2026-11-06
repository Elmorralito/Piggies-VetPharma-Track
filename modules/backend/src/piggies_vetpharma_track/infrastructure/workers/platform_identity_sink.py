"""Outbox sink for platform Cognito invite/offboard side effects."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.auth.cognito_admin import CognitoAdminPort
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import OutboxEvent
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from piggies_vetpharma_track.infrastructure.workers.outbox_relay import OutboxSink, log_outbox_sink

logger = logging.getLogger(__name__)

_EVENT_USER_DEACTIVATED = "identity.user_deactivated"
_EVENT_USER_CREATED = "identity.user_created"


def _email_fingerprint(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:12]


def build_platform_identity_sink(
    *,
    session_factory: sessionmaker[Session],
    cognito_admin: CognitoAdminPort,
    invite_tenant_slugs: frozenset[str] = frozenset(),
    fallback: OutboxSink = log_outbox_sink,
) -> OutboxSink:
    """Handle identity.user_created (invite) and identity.user_deactivated.

    Cognito AdminCreateUser runs only when ``send_platform_invite`` is true **and**
    the event tenant slug is in ``invite_tenant_slugs`` (admin tenant allowlist).
    """

    def sink(event: OutboxEvent) -> bool:
        if event.event_type == _EVENT_USER_CREATED:
            return _handle_user_created(
                event,
                session_factory=session_factory,
                cognito_admin=cognito_admin,
                invite_tenant_slugs=invite_tenant_slugs,
            )
        if event.event_type == _EVENT_USER_DEACTIVATED:
            return _handle_user_deactivated(event, session_factory, cognito_admin)
        return fallback(event)

    return sink


def _handle_user_created(
    event: OutboxEvent,
    *,
    session_factory: sessionmaker[Session],
    cognito_admin: CognitoAdminPort,
    invite_tenant_slugs: frozenset[str],
) -> bool:
    payload = event.payload if isinstance(event.payload, dict) else {}
    if payload.get("send_platform_invite") is not True:
        return True
    if not invite_tenant_slugs:
        logger.info(
            "skip cognito invite; COGNITO_INVITE_TENANT_SLUGS empty event_id=%s",
            event.id,
        )
        return True
    slug = _tenant_slug(session_factory, event.tenant_id)
    if slug is None or slug not in invite_tenant_slugs:
        logger.info(
            "skip cognito invite; tenant slug not allowlisted slug=%s event_id=%s",
            slug or "?",
            event.id,
        )
        return True
    email = _email_from_payload(payload)
    if not email:
        logger.warning(
            "identity.user_created missing email event_id=%s; acking",
            event.id,
        )
        return True
    try:
        cognito_admin.invite_user_by_email(email=email)
    except Exception:
        logger.exception(
            "cognito invite failed email_fp=%s event_id=%s",
            _email_fingerprint(email),
            event.id,
        )
        return False
    return True


def _handle_user_deactivated(
    event: OutboxEvent,
    session_factory: sessionmaker[Session],
    cognito_admin: CognitoAdminPort,
) -> bool:
    email = _email_from_payload(event.payload)
    if not email:
        logger.warning(
            "identity.user_deactivated missing email event_id=%s; acking",
            event.id,
        )
        return True
    if _active_memberships_for_email(session_factory, email) > 0:
        logger.info(
            "skip cognito disable; active memberships remain email_fp=%s event_id=%s",
            _email_fingerprint(email),
            event.id,
        )
        return True
    try:
        cognito_admin.disable_user_by_email(email=email)
    except Exception:
        logger.exception(
            "cognito disable failed email_fp=%s event_id=%s",
            _email_fingerprint(email),
            event.id,
        )
        return False
    return True


def _email_from_payload(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    raw = payload.get("email")
    return raw.strip() if isinstance(raw, str) else ""


def _tenant_slug(session_factory: sessionmaker[Session], tenant_id: UUID) -> str | None:
    session = session_factory()
    try:
        row = session.execute(select(Tenant.slug).where(Tenant.id == tenant_id)).scalar_one_or_none()
        return row.strip().lower() if isinstance(row, str) and row.strip() else None
    finally:
        session.close()


def _active_memberships_for_email(session_factory: sessionmaker[Session], email: str) -> int:
    """Count active app_user rows across tenants with per-tenant RLS binds.

    ``Tenant`` has no RLS; ``app_user`` does under ``piggies_app``. Binding each
    tenant GUC avoids a false zero-count that would disable Cognito while another
    tenant still has an active membership.
    """
    session = session_factory()
    try:
        tenant_ids = list(session.execute(select(Tenant.id)).scalars())
        total = 0
        for tid in tenant_ids:
            set_tenant_rls_context(session, tid)
            count = session.execute(
                select(func.count())
                .select_from(AppUser)
                .where(
                    func.lower(AppUser.email) == func.lower(email),
                    AppUser.is_active.is_(True),
                )
            ).scalar_one()
            total += int(count or 0)
            if total > 0:
                return total
        return total
    finally:
        session.close()


def compose_outbox_sink(
    *,
    session_factory: sessionmaker[Session],
    cognito_admin: CognitoAdminPort,
    invite_tenant_slugs: frozenset[str] = frozenset(),
) -> Callable[[OutboxEvent], bool]:
    """Worker entry: identity invite/offboard + default ACK for everything else."""
    return build_platform_identity_sink(
        session_factory=session_factory,
        cognito_admin=cognito_admin,
        invite_tenant_slugs=invite_tenant_slugs,
        fallback=log_outbox_sink,
    )
