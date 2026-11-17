"""Insights access errors. Each carries a stable code the HTTP layer returns as-is."""

from __future__ import annotations

from typing import Any

from piggies_vetpharma_track.domain.identity.errors import AuthorizationError


class InsightsScopeForbiddenError(AuthorizationError):
    """An explicit filter names a site outside the caller's horizon."""

    error_code = "INSIGHTS_SCOPE_FORBIDDEN"


class InsightsCostForbiddenError(AuthorizationError):
    """The read is cost-only and the caller cannot see money."""

    error_code = "INSIGHTS_COST_FORBIDDEN"


class InsightsFeatureDisabledError(AuthorizationError):
    """The read depends on a tenant feature that is switched off (for example compliance)."""

    error_code = "INSIGHTS_FEATURE_DISABLED"


class InsightsInvalidQueryError(Exception):
    """A range, grouping, bucket, or filter combination this read does not support."""

    error_code = "INSIGHTS_INVALID_QUERY"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class InsightsRangeTooLargeError(InsightsInvalidQueryError, ValueError):
    """The range is longer than ``insights_max_range_days`` allows."""

    error_code = "INSIGHTS_RANGE_TOO_LARGE"


class InsightsConfigError(Exception):
    """A configuration write the caller may not make as asked. ``http_status`` is the HTTP mapping."""

    error_code = "INSIGHTS_CONFIG_INVALID"
    http_status = 422

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class InsightsConfigInvalidError(InsightsConfigError):
    """A value, level, subject, or rule the catalog or the tenant's data does not allow."""


class InsightsConfigNotFoundError(InsightsConfigError):
    """The override or user a write refers to does not exist in this tenant."""

    error_code = "INSIGHTS_CONFIG_NOT_FOUND"
    http_status = 404


class InsightsJobNotFoundError(InsightsConfigError):
    """An async Insights job id is unknown or its artifact is not ready yet."""

    error_code = "INSIGHTS_JOB_NOT_FOUND"
    http_status = 404


class StaleInsightsConfigError(InsightsConfigError):
    """Someone else changed the row since the caller read it. Reload and retry."""

    error_code = "STALE_VERSION"
    http_status = 409
