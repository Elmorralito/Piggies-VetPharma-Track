"""Standard API error envelope and exception handlers."""

# pylint: disable=too-many-lines

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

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
    get_correlation_id,
    get_idempotency_key,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_corrector import (
    LedgerTransactionNotFoundError,
)

_LOG = logging.getLogger("piggies_vetpharma_track.api.errors")


class ErrorBody(BaseModel):
    """Stable error shape used across the API boundary."""

    error_code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Top-level error response wrapper."""

    error: ErrorBody


def _error_response(
    *,
    status_code: int,
    error_code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorBody(error_code=error_code, message=message, details=details or {}),
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())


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


def register_exception_handlers(app: FastAPI) -> None:  # pylint: disable=too-many-locals,too-many-statements
    """Map domain authentication and authorization errors to HTTP responses."""

    @app.exception_handler(ExternalLoginRejectedError)
    async def handle_external_login_rejected(
        _request: Request,
        exc: ExternalLoginRejectedError,
    ) -> JSONResponse:
        _log_api_error(
            status_code=401,
            error_code=exc.error_code,
            message=f"reason={exc.reason}",
        )
        return _error_response(status_code=401, error_code=exc.error_code, message="Invalid credentials")

    @app.exception_handler(ExternalLoginTenantRequiredError)
    async def handle_external_login_tenant_required(
        _request: Request,
        exc: ExternalLoginTenantRequiredError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=422, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(OAuthProviderDisabledError)
    async def handle_oauth_provider_disabled(
        _request: Request,
        exc: OAuthProviderDisabledError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=404, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(InvalidCredentialsError)
    async def handle_invalid_credentials(
        _request: Request,
        exc: InvalidCredentialsError,
    ) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(TokenExpiredError)
    async def handle_token_expired(_request: Request, exc: TokenExpiredError) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(SessionIdleTimeoutError)
    async def handle_session_idle_timeout(
        _request: Request,
        exc: SessionIdleTimeoutError,
    ) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(MembershipInactiveError)
    async def handle_membership_inactive(
        _request: Request,
        exc: MembershipInactiveError,
    ) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(ApiTokenRevokedError)
    async def handle_api_token_revoked(_request: Request, exc: ApiTokenRevokedError) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(ApiTokenExpiredError)
    async def handle_api_token_expired(_request: Request, exc: ApiTokenExpiredError) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(ApiTokenPermissionRevokedError)
    async def handle_api_token_permission(_request: Request, exc: ApiTokenPermissionRevokedError) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(ApiTokenNotFoundError)
    async def handle_api_token_not_found(_request: Request, exc: ApiTokenNotFoundError) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=404, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(ApiTokenLimitError)
    async def handle_api_token_limit(_request: Request, exc: ApiTokenLimitError) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=409, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(InvalidTokenError)
    async def handle_invalid_token(_request: Request, exc: InvalidTokenError) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(AuthenticationError)
    async def handle_authentication(_request: Request, exc: AuthenticationError) -> JSONResponse:
        _log_api_error(status_code=401, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(LocationScopeError)
    async def handle_location_scope(_request: Request, exc: LocationScopeError) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LocationNotFoundError)
    async def handle_location_not_found(
        _request: Request,
        exc: LocationNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateLocationCodeError)
    async def handle_duplicate_location_code(
        _request: Request,
        exc: DuplicateLocationCodeError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PenBinHierarchyDisabledError)
    async def handle_pen_bin_hierarchy_disabled(
        _request: Request,
        exc: PenBinHierarchyDisabledError,
    ) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LocationDomainError)
    async def handle_location_domain(
        _request: Request,
        exc: LocationDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(InventoryItemNotFoundError)
    async def handle_inventory_item_not_found(
        _request: Request,
        exc: InventoryItemNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReferenceProductNotFoundError)
    async def handle_reference_product_not_found(
        _request: Request,
        exc: ReferenceProductNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateInventoryItemCodeError)
    async def handle_duplicate_inventory_item_code(
        _request: Request,
        exc: DuplicateInventoryItemCodeError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateReferenceProductCodeError)
    async def handle_duplicate_reference_product_code(
        _request: Request,
        exc: DuplicateReferenceProductCodeError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateReferenceProductNameError)
    async def handle_duplicate_reference_product_name(
        _request: Request,
        exc: DuplicateReferenceProductNameError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CatalogInUseError)
    async def handle_catalog_in_use(
        _request: Request,
        exc: CatalogInUseError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CatalogRepointInvalidError)
    async def handle_catalog_repoint_invalid(
        _request: Request,
        exc: CatalogRepointInvalidError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CatalogDomainError)
    async def handle_catalog_domain(
        _request: Request,
        exc: CatalogDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(RationNotFoundError)
    async def handle_ration_not_found(
        _request: Request,
        exc: RationNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(FeedBatchNotFoundError)
    async def handle_feed_batch_not_found(
        _request: Request,
        exc: FeedBatchNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateRationVersionError)
    async def handle_duplicate_ration_version(
        _request: Request,
        exc: DuplicateRationVersionError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateFeedBatchLotCodeError)
    async def handle_duplicate_feed_batch_lot_code(
        _request: Request,
        exc: DuplicateFeedBatchLotCodeError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(FeedMillDomainError)
    async def handle_feed_mill_domain(
        _request: Request,
        exc: FeedMillDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(InsightsInvalidQueryError)
    async def handle_insights_invalid_query(_request: Request, exc: InsightsInvalidQueryError) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=422, error_code=exc.error_code, message=exc.message, details=exc.details)

    @app.exception_handler(InsightsConfigError)
    async def handle_insights_config(_request: Request, exc: InsightsConfigError) -> JSONResponse:
        _log_api_error(status_code=exc.http_status, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=exc.http_status, error_code=exc.error_code, message=exc.message, details=exc.details
        )

    @app.exception_handler(AuthorizationError)
    async def handle_authorization(_request: Request, exc: AuthorizationError) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(UserNotFoundError)
    async def handle_user_not_found(_request: Request, exc: UserNotFoundError) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(InvalidActivityFilterError)
    async def handle_invalid_activity_filter(
        _request: Request,
        exc: InvalidActivityFilterError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(status_code=422, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(DuplicateUserEmailError)
    async def handle_duplicate_user_email(
        _request: Request,
        exc: DuplicateUserEmailError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PasswordChangeNotAllowedError)
    async def handle_password_change_not_allowed(
        _request: Request,
        exc: PasswordChangeNotAllowedError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CannotDeactivateSelfError)
    async def handle_cannot_deactivate_self(
        _request: Request,
        exc: CannotDeactivateSelfError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CannotDeactivateLastAdminError)
    async def handle_cannot_deactivate_last_admin(
        _request: Request,
        exc: CannotDeactivateLastAdminError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(SessionRevokeFailedError)
    async def handle_session_revoke_failed(
        _request: Request,
        exc: SessionRevokeFailedError,
    ) -> JSONResponse:
        _log_api_error(status_code=503, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=503,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(AccessRequestNotFoundError)
    async def handle_access_request_not_found(
        _request: Request,
        exc: AccessRequestNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(AccessRequestConflictError)
    async def handle_access_request_conflict(
        _request: Request,
        exc: AccessRequestConflictError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(VfdAuthorizationRequiredError)
    async def handle_vfd_authorization_required(
        _request: Request,
        exc: VfdAuthorizationRequiredError,
    ) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(VfdNotApplicableError)
    async def handle_vfd_not_applicable(
        _request: Request,
        exc: VfdNotApplicableError,
    ) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DoseLimitExceededError)
    async def handle_dose_limit_exceeded(
        _request: Request,
        exc: DoseLimitExceededError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DoseUomMismatchError)
    async def handle_dose_uom_mismatch(
        _request: Request,
        exc: DoseUomMismatchError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(AnimalGroupNotFoundError)
    async def handle_animal_group_not_found(
        _request: Request,
        exc: AnimalGroupNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(VfdNotFoundError)
    async def handle_vfd_not_found(
        _request: Request,
        exc: VfdNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(VfdAlreadyRevokedError)
    async def handle_vfd_already_revoked(
        _request: Request,
        exc: VfdAlreadyRevokedError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateAnimalGroupCodeError)
    async def handle_duplicate_animal_group_code(
        _request: Request,
        exc: DuplicateAnimalGroupCodeError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(VfdEvidenceNotFoundError)
    async def handle_vfd_evidence_not_found(
        _request: Request,
        exc: VfdEvidenceNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ComplianceDomainError)
    async def handle_compliance_domain(
        _request: Request,
        exc: ComplianceDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(InsufficientStockError)
    async def handle_insufficient_stock(
        _request: Request,
        exc: InsufficientStockError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LotDomainError)
    async def handle_lot_domain(_request: Request, exc: LotDomainError) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LedgerAlreadyCorrectedError)
    async def handle_ledger_already_corrected(
        _request: Request,
        exc: LedgerAlreadyCorrectedError,
    ) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LedgerDomainError)
    async def handle_ledger_domain(_request: Request, exc: LedgerDomainError) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(TransferNotFoundError)
    async def handle_transfer_not_found(
        _request: Request,
        exc: TransferNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(TransferStateConflictError)
    async def handle_transfer_state_conflict(
        _request: Request,
        exc: TransferStateConflictError,
    ) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(TransferDomainError)
    async def handle_transfer_domain(_request: Request, exc: TransferDomainError) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CountNotFoundError)
    async def handle_count_not_found(
        _request: Request,
        exc: CountNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CountStateConflictError)
    async def handle_count_state_conflict(
        _request: Request,
        exc: CountStateConflictError,
    ) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CountDomainError)
    async def handle_count_domain(_request: Request, exc: CountDomainError) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseOrderLineNotFoundError)
    async def handle_po_line_not_found(
        _request: Request,
        exc: PurchaseOrderLineNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseOrderNotFoundError)
    async def handle_purchase_order_not_found(
        _request: Request,
        exc: PurchaseOrderNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(AttachmentNotFoundError)
    async def handle_attachment_not_found(
        _request: Request,
        exc: AttachmentNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(SupplierNotFoundError)
    async def handle_supplier_not_found(
        _request: Request,
        exc: SupplierNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(SupplierInUseError)
    async def handle_supplier_in_use(
        _request: Request,
        exc: SupplierInUseError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseOrderAlreadyConfirmedError)
    async def handle_po_already_confirmed(
        _request: Request,
        exc: PurchaseOrderAlreadyConfirmedError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateSupplierCodeError)
    async def handle_duplicate_supplier_code(
        _request: Request,
        exc: DuplicateSupplierCodeError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicatePoNumberError)
    async def handle_duplicate_po_number(
        _request: Request,
        exc: DuplicatePoNumberError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReceiptImportNotFoundError)
    async def handle_receipt_import_not_found(
        _request: Request,
        exc: ReceiptImportNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReceiptAiAssistFeedbackNotFoundError)
    async def handle_receipt_ai_assist_feedback_not_found(
        _request: Request,
        exc: ReceiptAiAssistFeedbackNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DuplicateReceiptDocumentError)
    async def handle_duplicate_receipt_document(
        _request: Request,
        exc: DuplicateReceiptDocumentError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReceiptImportStateConflictError)
    async def handle_receipt_import_state_conflict(
        _request: Request,
        exc: ReceiptImportStateConflictError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReceiptIntelligenceError)
    async def handle_receipt_intelligence(
        _request: Request,
        exc: ReceiptIntelligenceError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ProcurementDomainError)
    async def handle_procurement_domain(
        _request: Request,
        exc: ProcurementDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LedgerTransactionNotFoundError)
    async def handle_ledger_transaction_not_found(
        _request: Request,
        exc: LedgerTransactionNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReplenishmentNotFoundError)
    async def handle_replenishment_not_found(
        _request: Request,
        exc: ReplenishmentNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(StaleVersionError)
    async def handle_stale_version(_request: Request, exc: StaleVersionError) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_STALE_APPROVAL)
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseRequestStaleVersionError)
    async def handle_purchase_request_stale_version(
        _request: Request,
        exc: PurchaseRequestStaleVersionError,
    ) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_STALE_APPROVAL)
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseRequestNotFoundError)
    async def handle_purchase_request_not_found(
        _request: Request,
        exc: PurchaseRequestNotFoundError,
    ) -> JSONResponse:
        _log_api_error(status_code=404, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=404,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseRequestStateConflictError)
    async def handle_purchase_request_state_conflict(
        _request: Request,
        exc: PurchaseRequestStateConflictError,
    ) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseRequestSelfApprovalError)
    async def handle_purchase_request_self_approval(
        _request: Request,
        exc: PurchaseRequestSelfApprovalError,
    ) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseRequestNotApprovedError)
    async def handle_purchase_request_not_approved(
        _request: Request,
        exc: PurchaseRequestNotApprovedError,
    ) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseOrderCancelConflictError)
    async def handle_po_cancel_conflict(
        _request: Request,
        exc: PurchaseOrderCancelConflictError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseOrderAlreadyCancelledError)
    async def handle_po_already_cancelled(
        _request: Request,
        exc: PurchaseOrderAlreadyCancelledError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseOrderNotCancelledError)
    async def handle_po_not_cancelled(
        _request: Request,
        exc: PurchaseOrderNotCancelledError,
    ) -> JSONResponse:
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PurchaseRequestDomainError)
    async def handle_purchase_request_domain(
        _request: Request,
        exc: PurchaseRequestDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReplenishmentStateConflictError)
    async def handle_replenishment_state_conflict(
        _request: Request,
        exc: ReplenishmentStateConflictError,
    ) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(DispatchNotApprovedError)
    async def handle_dispatch_not_approved(
        _request: Request,
        exc: DispatchNotApprovedError,
    ) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ReplenishmentDomainError)
    async def handle_replenishment_domain(
        _request: Request,
        exc: ReplenishmentDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(IdempotencyKeyMissingError)
    async def handle_idempotency_key_missing(
        _request: Request,
        exc: IdempotencyKeyMissingError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(IdempotencyKeyConflictError)
    async def handle_idempotency_key_conflict(
        _request: Request,
        exc: IdempotencyKeyConflictError,
    ) -> JSONResponse:
        get_platform_metrics().increment(name=METRIC_LOCK_CONSISTENCY_FAILURE)
        _log_api_error(status_code=409, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(TenantModuleDisabledError)
    async def handle_tenant_module_disabled(
        _request: Request,
        exc: TenantModuleDisabledError,
    ) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(PlatformDomainError)
    async def handle_platform_domain(
        _request: Request,
        exc: PlatformDomainError,
    ) -> JSONResponse:
        _log_api_error(status_code=422, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(ValueError)
    async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
        message = str(exc) or "Invalid request"
        _log_api_error(status_code=422, error_code="VALIDATION_ERROR", message=message)
        return _error_response(
            status_code=422,
            error_code="VALIDATION_ERROR",
            message=message,
            details={},
        )
