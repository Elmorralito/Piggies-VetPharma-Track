"""Pure rules for linking an external identity to an existing tenant user."""

from __future__ import annotations

GOOGLE_PROVIDER = "google"
GITHUB_PROVIDER = "github"
COGNITO_PROVIDER = "cognito"
# Direct browser OAuth (LAN / pre-cutover). Cognito Hosted UI is separate.
DIRECT_OAUTH_PROVIDERS: frozenset[str] = frozenset({GOOGLE_PROVIDER, GITHUB_PROVIDER})
# All providers that may be stored on external_identity / selection tickets.
PROVIDERS: frozenset[str] = frozenset({GOOGLE_PROVIDER, GITHUB_PROVIDER, COGNITO_PROVIDER})

GOOGLE_ISSUER = "https://accounts.google.com"
GITHUB_ISSUER = "https://github.com"
_GOOGLE_ISSUERS = frozenset({GOOGLE_ISSUER, "accounts.google.com"})
_COGNITO_ISSUER_PREFIX = "https://cognito-idp."

_GITHUB_NOREPLY_DOMAIN = "@users.noreply.github.com"


def canonical_issuer(provider: str, issuer: str) -> str | None:
    """Return the stored issuer, or None when the claim is not that provider."""
    if provider == GOOGLE_PROVIDER and issuer in _GOOGLE_ISSUERS:
        return GOOGLE_ISSUER
    if provider == GITHUB_PROVIDER and issuer == GITHUB_ISSUER:
        return GITHUB_ISSUER
    if provider == COGNITO_PROVIDER and issuer.startswith(_COGNITO_ISSUER_PREFIX) and ".amazonaws.com/" in issuer:
        return issuer.rstrip("/")
    return None


def normalize_email(email: str) -> str:
    """Strip and lowercase an email for tenant-scoped comparison."""
    return email.strip().lower()


def is_github_private_email(email: str) -> bool:
    """True for GitHub noreply addresses, which must not link an account."""
    lowered = normalize_email(email)
    if lowered.endswith(_GITHUB_NOREPLY_DOMAIN):
        return True
    local = lowered.split("@", 1)[0]
    return local == "noreply"
