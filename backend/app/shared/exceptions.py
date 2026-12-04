from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class SaitechError(Exception):
    """Base domain exception."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "DOMAIN_ERROR"

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if error_code:
            self.error_code = error_code


class NotFoundError(SaitechError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "NOT_FOUND"


class ConflictError(SaitechError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"


class UnauthorizedError(SaitechError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "UNAUTHORIZED"


class ForbiddenError(SaitechError):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "FORBIDDEN"


class DomainValidationError(SaitechError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    error_code = "VALIDATION_ERROR"


class InsufficientStockError(SaitechError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "INSUFFICIENT_STOCK"


class UnbalancedJournalError(SaitechError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    error_code = "UNBALANCED_JOURNAL"


def register_exception_handlers(app: FastAPI) -> None:
    """Register global domain exception handlers returning structured JSON errors."""

    @app.exception_handler(SaitechError)
    async def saitech_error_handler(request: Request, exc: SaitechError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "detail": exc.message,
                "path": str(request.url.path),
            },
        )
