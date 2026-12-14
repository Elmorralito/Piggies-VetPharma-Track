"""Standard API error envelope and exception handlers.

Every error body is ``{"error": {"error_code", "message", "details", "correlation_id"}}``,
built with ``papita.core.errors.error_body``. Domain errors resolve through ``_ERROR_SPECS``.
"""

# pylint: disable=too-many-lines

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Protocol, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from papita.core.errors import error_body
from starlette.exceptions import HTTPException as StarletteHTTPException

from piggies_vetpharma_track.application.use_cases.list_user_activity import (
    InvalidActivityFilterError,
)
from piggies_vetpharma_track.application.use_cases.manage_tenant_access_requests import (
    AccessRequestConflictError,
    AccessRequestNotFoundError,
)
from piggies_vetpharma_track.domain.catalog.errors import (
    CatalogDomainError,
    CatalogInUseError,
    CatalogRepointInvalidError,
    DuplicateInventoryItemCodeError,
    DuplicateReferenceProductCodeError,
    DuplicateReferenceProductNameError,
    InventoryItemNotFoundError,
    ReferenceProductNotFoundError,
)
from piggies_vetpharma_track.domain.compliance.errors import (
    AnimalGroupNotFoundError,
    ComplianceDomainError,
    DoseLimitExceededError,
    DoseUomMismatchError,
    DuplicateAnimalGroupCodeError,
    VfdAlreadyRevokedError,
    VfdAuthorizationRequiredError,
    VfdEvidenceNotFoundError,
    VfdNotApplicableError,
    VfdNotFoundError,
)
from piggies_vetpharma_track.domain.counts.errors import (
    CountDomainError,
    CountNotFoundError,
    CountStateConflictError,
)
from piggies_vetpharma_track.domain.feed_mill.errors import (
    DuplicateFeedBatchLotCodeError,
    DuplicateRationVersionError,
    FeedBatchNotFoundError,
    FeedMillDomainError,
    RationNotFoundError,
)
from piggies_vetpharma_track.domain.identity.errors import (
    ApiTokenExpiredError,
    ApiTokenLimitError,
    ApiTokenNotFoundError,
    ApiTokenPermissionRevokedError,
    ApiTokenRevokedError,
    AuthenticationError,
    AuthorizationError,
    CannotDeactivateLastAdminError,
    CannotDeactivateSelfError,
    DuplicateUserEmailError,
    ExternalLoginRejectedError,
    ExternalLoginTenantRequiredError,
    InvalidCredentialsError,
    InvalidTokenError,
    LocationScopeError,
    MembershipInactiveError,
    OAuthProviderDisabledError,
    PasswordChangeNotAllowedError,
    SessionIdleTimeoutError,
    SessionRevokeFailedError,
    TokenExpiredError,
    UserNotFoundError,
)
from piggies_vetpharma_track.domain.insights.errors import InsightsConfigError, InsightsInvalidQueryError
from piggies_vetpharma_track.domain.ledger.errors import (
    LedgerAlreadyCorrectedError,
    LedgerDomainError,
)
from piggies_vetpharma_track.domain.location.errors import (
    DuplicateLocationCodeError,
    LocationDomainError,
    LocationNotFoundError,
    PenBinHierarchyDisabledError,
)
from piggies_vetpharma_track.domain.lots.errors import InsufficientStockError, LotDomainError
from piggies_vetpharma_track.domain.platform import (
    IdempotencyKeyConflictError,
    IdempotencyKeyMissingError,
    PlatformDomainError,
    TenantModuleDisabledError,
)
from piggies_vetpharma_track.domain.procurement.errors import (
    AttachmentNotFoundError,
    DuplicatePoNumberError,
    DuplicateSupplierCodeError,
    ProcurementDomainError,
    PurchaseOrderAlreadyCancelledError,
    PurchaseOrderAlreadyConfirmedError,
    PurchaseOrderCancelConflictError,
    PurchaseOrderLineNotFoundError,
    PurchaseOrderNotCancelledError,
    PurchaseOrderNotFoundError,
    SupplierInUseError,
    SupplierNotFoundError,
)
from piggies_vetpharma_track.domain.purchase_request.errors import (
    PurchaseRequestDomainError,
    PurchaseRequestNotApprovedError,
    PurchaseRequestNotFoundError,
    PurchaseRequestSelfApprovalError,
    PurchaseRequestStateConflictError,
)
from piggies_vetpharma_track.domain.purchase_request.errors import (
    StaleVersionError as PurchaseRequestStaleVersionError,
)
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    DuplicateReceiptDocumentError,
    ReceiptAiAssistFeedbackNotFoundError,
    ReceiptImportNotFoundError,
    ReceiptImportStateConflictError,
    ReceiptIntelligenceError,
)
from piggies_vetpharma_track.domain.replenishment.errors import (
    DispatchNotApprovedError,
    ReplenishmentDomainError,
    ReplenishmentNotFoundError,
    ReplenishmentStateConflictError,
    StaleVersionError,
)
from piggies_vetpharma_track.domain.transfers.errors import (
    TransferDomainError,
    TransferNotFoundError,
    TransferStateConflictError,
)
from piggies_vetpharma_track.infrastructure.observability.metric_names import (
    METRIC_COMPLIANCE_HTTP,
    METRIC_LOCK_CONSISTENCY_FAILURE,
    METRIC_STALE_APPROVAL,
)
from piggies_vetpharma_track.infrastructure.observability.metrics import get_platform_metrics
from piggies_vetpharma_track.infrastructure.observability.request_context import (
    CORRELATION_HEADER,
    get_correlation_id,
    get_idempotency_key,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_corrector import (
    LedgerTransactionNotFoundError,
)

_LOG = logging.getLogger("piggies_vetpharma_track.api.errors")


@dataclass(frozen=True, slots=True)
class _ErrorSpec:
    """How one exception type renders. A ``None`` field reads the value from the exception instance.

    ``status`` and ``code`` default to the instance's ``http_status`` and ``error_code``; ``message`` is
    the exception's own ``message`` unless pinned here. ``details`` is exposed only where a handler
    exposed it before, so bodies stay exactly as they were.
    """

    status: int | None = None
    code: str | None = None
    message: str | None = None
    message_from_str: bool = False
    details: bool = False
    log_reason: bool = False
    metrics: tuple[str, ...] = ()


class _DomainErrorFields(Protocol):
    """Attributes registered domain exceptions carry. Read only where the table says so."""

    http_status: int
    error_code: str
    message: str
    reason: str
    details: Mapping[str, Any]


def _spec_group(
    status: int | None,
    *,
    details: bool,
    metrics: tuple[str, ...] = (),
    types: tuple[type[Exception], ...],
) -> dict[type[Exception], _ErrorSpec]:
    """Give every type in ``types`` the same status, details and metric rule."""
    return {exc_type: _ErrorSpec(status=status, details=details, metrics=metrics) for exc_type in types}


# Domain and identity errors. Lookup walks the exception's MRO, so a subclass with its own entry
# (for example ExternalLoginRejectedError under InvalidCredentialsError) wins over its base.
# Verified by tests/contracts/test_error_shapes.py against error_shapes.v1.json.
_ERROR_SPECS: dict[type[Exception], _ErrorSpec] = {
    ExternalLoginRejectedError: _ErrorSpec(status=401, message="Invalid credentials", log_reason=True),
    ValueError: _ErrorSpec(status=422, code="VALIDATION_ERROR", message_from_str=True),
    InsightsConfigError: _ErrorSpec(details=True),
    **_spec_group(
        401,
        details=False,
        types=(
            ApiTokenExpiredError,
            ApiTokenPermissionRevokedError,
            ApiTokenRevokedError,
            AuthenticationError,
            InvalidCredentialsError,
            InvalidTokenError,
            MembershipInactiveError,
            SessionIdleTimeoutError,
            TokenExpiredError,
        ),
    ),
    **_spec_group(
        403,
        details=True,
        types=(
            AuthorizationError,
            DispatchNotApprovedError,
            PenBinHierarchyDisabledError,
            PurchaseRequestNotApprovedError,
            PurchaseRequestSelfApprovalError,
            TenantModuleDisabledError,
            VfdAuthorizationRequiredError,
            VfdNotApplicableError,
        ),
    ),
    **_spec_group(
        404,
        details=False,
        types=(
            ApiTokenNotFoundError,
            OAuthProviderDisabledError,
        ),
    ),
    **_spec_group(
        404,
        details=True,
        types=(
            AccessRequestNotFoundError,
            AnimalGroupNotFoundError,
            AttachmentNotFoundError,
            CountNotFoundError,
            FeedBatchNotFoundError,
            InventoryItemNotFoundError,
            LedgerTransactionNotFoundError,
            LocationNotFoundError,
            PurchaseOrderLineNotFoundError,
            PurchaseOrderNotFoundError,
            PurchaseRequestNotFoundError,
            RationNotFoundError,
            ReceiptAiAssistFeedbackNotFoundError,
            ReceiptImportNotFoundError,
            ReferenceProductNotFoundError,
            ReplenishmentNotFoundError,
            SupplierNotFoundError,
            TransferNotFoundError,
            UserNotFoundError,
            VfdEvidenceNotFoundError,
            VfdNotFoundError,
        ),
    ),
    **_spec_group(409, details=False, types=(ApiTokenLimitError,)),
    **_spec_group(
        409,
        details=True,
        types=(
            AccessRequestConflictError,
            CannotDeactivateLastAdminError,
            CannotDeactivateSelfError,
            CatalogInUseError,
            DuplicateAnimalGroupCodeError,
            DuplicateFeedBatchLotCodeError,
            DuplicateInventoryItemCodeError,
            DuplicateLocationCodeError,
            DuplicatePoNumberError,
            DuplicateRationVersionError,
            DuplicateReceiptDocumentError,
            DuplicateReferenceProductCodeError,
            DuplicateReferenceProductNameError,
            DuplicateSupplierCodeError,
            DuplicateUserEmailError,
            PurchaseOrderAlreadyCancelledError,
            PurchaseOrderAlreadyConfirmedError,
            PurchaseOrderCancelConflictError,
            PurchaseOrderNotCancelledError,
            ReceiptImportStateConflictError,
            SupplierInUseError,
            VfdAlreadyRevokedError,
        ),
    ),
    **_spec_group(
        409,
        details=True,
        metrics=(METRIC_LOCK_CONSISTENCY_FAILURE,),
        types=(
            CountStateConflictError,
            IdempotencyKeyConflictError,
            LedgerAlreadyCorrectedError,
            PurchaseRequestStateConflictError,
            ReplenishmentStateConflictError,
            TransferStateConflictError,
        ),
    ),
    **_spec_group(
        409,
        details=True,
        metrics=(
            METRIC_STALE_APPROVAL,
            METRIC_LOCK_CONSISTENCY_FAILURE,
        ),
        types=(
            PurchaseRequestStaleVersionError,
            StaleVersionError,
        ),
    ),
    **_spec_group(
        422,
        details=False,
        types=(
            ExternalLoginTenantRequiredError,
            InvalidActivityFilterError,
        ),
    ),
    **_spec_group(
        422,
        details=True,
        types=(
            CatalogDomainError,
            CatalogRepointInvalidError,
            ComplianceDomainError,
            CountDomainError,
            DoseLimitExceededError,
            DoseUomMismatchError,
            FeedMillDomainError,
            IdempotencyKeyMissingError,
            InsightsInvalidQueryError,
            InsufficientStockError,
            LedgerDomainError,
            LocationDomainError,
            LocationScopeError,
            LotDomainError,
            PasswordChangeNotAllowedError,
            PlatformDomainError,
            ProcurementDomainError,
            PurchaseRequestDomainError,
            ReceiptIntelligenceError,
            ReplenishmentDomainError,
            TransferDomainError,
        ),
    ),
    **_spec_group(503, details=True, types=(SessionRevokeFailedError,)),
}

# Errors raised by FastAPI, Starlette and the framework, rendered in the same envelope (B1, decision D6).
_HTTP_ERROR_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    503: "SERVICE_UNAVAILABLE",
}
_UNEXPECTED_ERROR_CODE = "INTERNAL_ERROR"


def _spec_for(exc: Exception) -> _ErrorSpec | None:
    """Closest registered ancestor of ``exc``: the same walk Starlette uses to pick a handler."""
    for klass in type(exc).__mro__:
        spec = _ERROR_SPECS.get(klass)
        if spec is not None:
            return spec
    return None


def _correlation_id(request: Request) -> str | None:
    """Id bound by CorrelationMiddleware, with the context var as fallback."""
    bound = getattr(request.state, "correlation_id", None)
    if isinstance(bound, str) and bound:
        return bound
    return get_correlation_id()


def _error_json(
    request: Request,
    status_code: int,
    error_code: str,
    message: str,
    *,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    correlation_id = _correlation_id(request)
    body = error_body(error_code, message, details=details, correlation_id=correlation_id)
    response_headers = dict(headers or {})
    # Responses built outside CorrelationMiddleware (unhandled 500s) would otherwise lack the header.
    if correlation_id:
        response_headers.setdefault(CORRELATION_HEADER, correlation_id)
    return JSONResponse(status_code=status_code, content=body, headers=response_headers)


def _log_api_error(*, status_code: int, error_code: str, message: str) -> None:
    """Emit structured, queryable error logs (NFR-7.1 / NFR-7.2)."""
    _LOG.warning(
        "api_error status_code=%s error_code=%s message=%s correlation_id=%s idempotency_key=%s",
        status_code,
        error_code,
        message,
        get_correlation_id(),
        get_idempotency_key(),
        extra={
            "status_code": status_code,
            "error_code": error_code,
            "correlation_id": get_correlation_id(),
            "idempotency_key": get_idempotency_key(),
        },
    )
    if status_code in {403, 422}:
        get_platform_metrics().increment(
            name=METRIC_COMPLIANCE_HTTP,
            labels={"status_code": str(status_code), "error_code": error_code},
        )


async def _handle_domain_error(request: Request, exc: Exception) -> JSONResponse:
    spec = _spec_for(exc)
    if spec is None:  # only registered types are routed here
        raise exc
    for metric_name in spec.metrics:
        get_platform_metrics().increment(name=metric_name)
    domain = cast(_DomainErrorFields, exc)
    status_code = spec.status if spec.status is not None else int(domain.http_status)
    error_code = spec.code if spec.code is not None else str(domain.error_code)
    if spec.message_from_str:
        message = str(exc) or "Invalid request"
    elif spec.message is not None:
        message = spec.message
    else:
        message = str(domain.message)
    log_message = f"reason={domain.reason}" if spec.log_reason else message
    _log_api_error(status_code=status_code, error_code=error_code, message=log_message)
    details = dict(domain.details) if spec.details else None
    return _error_json(request, status_code, error_code, message, details=details)


def _reason_phrase(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return "The request could not be completed."


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    # Not logged: unknown-route 404s and router 403s would flood the logs and the compliance metric.
    http_exc = cast(StarletteHTTPException, exc)
    error_code = _HTTP_ERROR_CODES.get(http_exc.status_code, "HTTP_ERROR")
    detail = http_exc.detail.strip() if isinstance(http_exc.detail, str) else ""
    return _error_json(
        request,
        http_exc.status_code,
        error_code,
        detail or _reason_phrase(http_exc.status_code),
        headers=dict(http_exc.headers) if http_exc.headers else None,
    )


async def _handle_request_validation(request: Request, exc: Exception) -> JSONResponse:
    # Input values are dropped on purpose: error responses never echo what the client sent.
    validation_exc = cast(RequestValidationError, exc)
    errors = [
        {"loc": list(item.get("loc", ())), "msg": str(item.get("msg", "")), "type": str(item.get("type", ""))}
        for item in validation_exc.errors()
    ]
    return _error_json(request, 422, "VALIDATION_ERROR", "Request validation failed.", details={"errors": errors})


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    _LOG.error(
        "Unhandled API error",
        exc_info=exc,
        extra={"error_code": _UNEXPECTED_ERROR_CODE, "correlation_id": _correlation_id(request)},
    )
    return _error_json(request, 500, _UNEXPECTED_ERROR_CODE, "Internal server error.")


def register_exception_handlers(app: FastAPI) -> None:
    """Render every error in the standard envelope, with ``correlation_id``.

    Registered domain types all share one handler that reads their table entry. FastAPI's own
    HTTP and validation errors and any unexpected exception get the same envelope.
    """
    for exc_type in _ERROR_SPECS:
        app.add_exception_handler(exc_type, _handle_domain_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_request_validation)
    app.add_exception_handler(Exception, _handle_unexpected)
