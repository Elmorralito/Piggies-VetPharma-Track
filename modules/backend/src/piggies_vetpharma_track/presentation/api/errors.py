"""Standard API error envelope and exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from piggies_vetpharma_track.domain.counts.errors import (
    CountDomainError,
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
from piggies_vetpharma_track.domain.ledger.errors import LedgerDomainError
from piggies_vetpharma_track.domain.lots.errors import InsufficientStockError, LotDomainError
from piggies_vetpharma_track.domain.replenishment.errors import (
    DispatchNotApprovedError,
    ReplenishmentDomainError,
    ReplenishmentStateConflictError,
    StaleVersionError,
)
from piggies_vetpharma_track.domain.transfers.errors import (
    TransferDomainError,
    TransferStateConflictError,
)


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


def register_exception_handlers(app: FastAPI) -> None:  # pylint: disable=too-many-locals
    """Map domain authentication and authorization errors to HTTP responses."""

    @app.exception_handler(InvalidCredentialsError)
    async def handle_invalid_credentials(
        _request: Request,
        exc: InvalidCredentialsError,
    ) -> JSONResponse:
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(TokenExpiredError)
    async def handle_token_expired(_request: Request, exc: TokenExpiredError) -> JSONResponse:
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(InvalidTokenError)
    async def handle_invalid_token(_request: Request, exc: InvalidTokenError) -> JSONResponse:
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(AuthenticationError)
    async def handle_authentication(_request: Request, exc: AuthenticationError) -> JSONResponse:
        return _error_response(status_code=401, error_code=exc.error_code, message=exc.message)

    @app.exception_handler(LocationScopeError)
    async def handle_location_scope(_request: Request, exc: LocationScopeError) -> JSONResponse:
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(AuthorizationError)
    async def handle_authorization(_request: Request, exc: AuthorizationError) -> JSONResponse:
        return _error_response(
            status_code=403,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(InsufficientStockError)
    async def handle_insufficient_stock(
        _request: Request,
        exc: InsufficientStockError,
    ) -> JSONResponse:
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LotDomainError)
    async def handle_lot_domain(_request: Request, exc: LotDomainError) -> JSONResponse:
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(LedgerDomainError)
    async def handle_ledger_domain(_request: Request, exc: LedgerDomainError) -> JSONResponse:
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(TransferStateConflictError)
    async def handle_transfer_state_conflict(
        _request: Request,
        exc: TransferStateConflictError,
    ) -> JSONResponse:
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(TransferDomainError)
    async def handle_transfer_domain(_request: Request, exc: TransferDomainError) -> JSONResponse:
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CountStateConflictError)
    async def handle_count_state_conflict(
        _request: Request,
        exc: CountStateConflictError,
    ) -> JSONResponse:
        return _error_response(
            status_code=409,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(CountDomainError)
    async def handle_count_domain(_request: Request, exc: CountDomainError) -> JSONResponse:
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(StaleVersionError)
    async def handle_stale_version(_request: Request, exc: StaleVersionError) -> JSONResponse:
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
        return _error_response(
            status_code=422,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )
