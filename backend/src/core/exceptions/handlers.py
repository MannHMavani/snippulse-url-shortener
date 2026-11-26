"""Global FastAPI exception handlers masking internal SQL/runtime errors."""

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from core.constants.messages.server_errors.common import MESSAGE_SERVER_INTERNAL_ERROR
from core.constants.messages.validation_errors.common import MESSAGE_VALIDATION_FAILED
from core.logging_config import Log
from core.response import APIError


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standardized exception handlers to the FastAPI application."""

    @app.exception_handler(APIError)
    async def handle_api_error(_request: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "message": exc.message,
                "error_code": exc.error_code,
                "data": exc.data,
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        sanitized_errors = [
            {
                "field": ".".join(str(part) for part in err.get("loc", ())),
                "message": str(err.get("msg", "Invalid value")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "success": False,
                "message": MESSAGE_VALIDATION_FAILED,
                "error_code": "VALIDATION_ERROR",
                "data": {"errors": sanitized_errors},
            },
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "message": message,
                "error_code": "HTTP_ERROR",
                "data": None,
            },
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        Log.error(
            "Unhandled application error",
            extra={"method": request.method, "path": request.url.path, "error": type(exc).__name__},
            exc_info=True,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": MESSAGE_SERVER_INTERNAL_ERROR,
                "error_code": "INTERNAL_SERVER_ERROR",
                "data": None,
            },
        )
