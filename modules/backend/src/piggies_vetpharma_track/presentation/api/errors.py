"""Standard API error envelope and exception handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from piggies_vetpharma_track.domain.compliance.errors import (
    AnimalGroupNotFoundError,
    ComplianceDomainError,
    DoseLimitExceededError,
    DoseUomMismatchError,
    VfdAuthorizationRequiredError,
    VfdEvidenceNotFoundError,
    VfdNotApplicableError,
)
from piggies_vetpharma_track.domain.counts.errors import (
    CountDomainError,
    CountNotFoundError,
    CountStateConflictError,
)
from piggies_vetpharma_track.domain.identity.errors import (
    AuthenticationError,
    AuthorizationError,
    InvalidCredentialsError,
    InvalidTokenError,
    LocationScopeError,
    TokenExpiredError,
)
from piggies_vetpharma_track.domain.ledger.errors import (
    LedgerAlreadyCorrectedError,
    LedgerDomainError,
)
from piggies_vetpharma_track.domain.lots.errors import InsufficientStockError, LotDomainError
from piggies_vetpharma_track.domain.platform import (
    IdempotencyKeyConflictError,
    IdempotencyKeyMissingError,
    PlatformDomainError,
)
from piggies_vetpharma_track.domain.procurement.errors import (
    ProcurementDomainError,
    PurchaseOrderLineNotFoundError,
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


def register_exception_handlers(app: FastAPI) -> None:  # pylint: disable=too-many-locals
    """Map domain authentication and authorization errors to HTTP responses."""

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

    @app.exception_handler(AuthorizationError)
    async def handle_authorization(_request: Request, exc: AuthorizationError) -> JSONResponse:
        _log_api_error(status_code=403, error_code=exc.error_code, message=exc.message)
        return _error_response(
            status_code=403,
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
