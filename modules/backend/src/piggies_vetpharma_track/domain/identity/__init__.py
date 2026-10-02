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
    assert_is_tenant_admin,
    has_role_at_site,
    has_tenant_admin,
)
from piggies_vetpharma_track.domain.identity.errors import (
    AuthenticationError,
    AuthorizationError,
    DuplicateUserEmailError,
    InvalidCredentialsError,
    InvalidTokenError,
    LocationScopeError,
    TokenExpiredError,
    UserNotFoundError,
)
from piggies_vetpharma_track.domain.identity.roles import (
    KNOWN_ROLE_CODES,
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_DISPLAY_NAMES,
    ROLE_LEDGER_WRITER,
    ROLE_TENANT_ADMIN,
    ROLE_VETERINARIAN,
    SITE_SCOPED_ROLE_CODES,
)

__all__ = [
    "AuthContext",
    "AuthenticationError",
    "AuthorizationError",
    "DuplicateUserEmailError",
    "InvalidCredentialsError",
    "InvalidTokenError",
    "IssuedAccessToken",
    "KNOWN_ROLE_CODES",
    "LocationScopeError",
    "ROLE_APPROVER",
    "ROLE_DISPATCH",
    "ROLE_DISPLAY_NAMES",
    "ROLE_LEDGER_WRITER",
    "ROLE_TENANT_ADMIN",
    "ROLE_VETERINARIAN",
    "SITE_SCOPED_ROLE_CODES",
    "SiteRoleGrant",
    "TokenExpiredError",
    "UserNotFoundError",
    "assert_can_approve_at_site",
    "assert_can_dispatch_at_site",
    "assert_can_write_ledger_at_site",
    "assert_has_role_at_site",
    "assert_is_tenant_admin",
    "has_role_at_site",
    "has_tenant_admin",
]
