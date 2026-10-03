"""Test doubles for site-scoped ledger authorization in persistence suites."""

from __future__ import annotations

from uuid import UUID, uuid4

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationSiteResolver
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext


class PresenceLedgerAuthorizer:
    """Resolves location → site without role checks (persistence-only double)."""

    def __init__(self, locations: LocationSiteResolver) -> None:
        self._locations = locations

    def assert_ledger_write(
        self,
        context: AuthContext,
        command: AuthorizeSiteActionCommand,
        permission: str | None = None,
    ) -> UUID:
        _ = permission
        return self._locations.resolve_site_id(
            tenant_id=context.tenant_id,
            location=command.location,
        )

    def assert_approval(
        self,
        context: AuthContext,
        command: AuthorizeSiteActionCommand,
    ) -> UUID:
        return self.assert_ledger_write(context, command)

    def assert_any_site_ledger_write(
        self,
        context: AuthContext,
        permission: str | None = None,
    ) -> None:
        """No-op for persistence suites (role checks covered elsewhere)."""
        _ = context, permission

    def assert_user_can_approve(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: AuthorizeSiteActionCommand,
    ) -> UUID:
        _ = user_id
        return self.assert_ledger_write(
            AuthContext(
                tenant_id=tenant_id,
                user_id=user_id,
                email="approver@example.com",
                role_codes=(),
                site_role_grants=(),
            ),
            command,
        )


def auth_context_for(*, tenant_id: UUID, user_id: UUID | None = None) -> AuthContext:
    """Minimal AuthContext for persistence handlers that now require context."""
    return AuthContext(
        tenant_id=tenant_id,
        user_id=user_id or uuid4(),
        email="persistence@example.com",
        role_codes=(),
        site_role_grants=(),
    )
