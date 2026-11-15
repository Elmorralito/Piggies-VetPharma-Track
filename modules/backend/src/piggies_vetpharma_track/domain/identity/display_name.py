"""Human-facing display names — never Cognito federation subjects."""

from __future__ import annotations

import re

# Cognito Hosted UI often puts ``Google_<sub>`` (and peers) in name / username claims.
_IDP_SUBJECT_PREFIX = re.compile(
    r"^(Google|Github|GitHub|Facebook|LoginWithAmazon|SignInWithApple|Apple)_",
    re.IGNORECASE,
)


def is_usable_display_name(value: str) -> bool:
    """True when ``value`` is fit to show as a person name in the workbench."""
    name = value.strip()
    if not name or "@" in name:
        return False
    return not bool(_IDP_SUBJECT_PREFIX.match(name))


def display_name_from_email(email: str) -> str:
    """Fallback label from the email local-part (invite / IdP-subject recovery)."""
    local = email.strip().split("@", 1)[0].strip()
    return (local or email.strip())[:255]
