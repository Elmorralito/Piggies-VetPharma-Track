"""Identity and authentication domain types."""

from piggies_vetpharma_track.domain.identity.auth_context import (
    AuthContext,
    IssuedAccessToken,
    SiteRoleGrant,
)
from piggies_vetpharma_track.domain.identity.authorization import (
    assert_can_approve_at_site,
    assert_can_dispatch_at_site,
    assert_can_write_ledger_at_site,
    assert_has_role_at_site,
    has_role_at_site,
)
from piggies_vetpharma_track.domain.identity.errors import (
    AuthenticationError,
    AuthorizationError,
    InvalidCredentialsError,
    InvalidTokenError,
    LocationScopeError,
    TokenExpiredError,
)
from piggies_vetpharma_track.domain.identity.roles import (
    KNOWN_ROLE_CODES,
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_LEDGER_WRITER,
)

__all__ = [
    "AuthContext",
    "AuthenticationError",
    "AuthorizationError",
    "InvalidCredentialsError",
    "InvalidTokenError",
    "IssuedAccessToken",
    "KNOWN_ROLE_CODES",
    "LocationScopeError",
    "ROLE_APPROVER",
    "ROLE_DISPATCH",
    "ROLE_LEDGER_WRITER",
    "SiteRoleGrant",
    "TokenExpiredError",
    "assert_can_approve_at_site",
    "assert_can_dispatch_at_site",
    "assert_can_write_ledger_at_site",
    "assert_has_role_at_site",
    "has_role_at_site",
]
