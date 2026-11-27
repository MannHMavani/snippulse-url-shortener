"""Standardized API response envelopes and exception types."""

from typing import Any

from fastapi import status
from fastapi.responses import JSONResponse


class APIResponse(JSONResponse):
    """Standardized JSON success/response envelope."""

    def __init__(
        self,
        message: str,
        data: Any = None,
        status_code: int = status.HTTP_200_OK,
        headers: dict[str, str] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "success": 200 <= status_code < 400,
            "message": message,
            "data": data,
        }
        super().__init__(content=payload, status_code=status_code, headers=headers)


class APIError(Exception):
    """Base HTTP domain exception handled globally."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "BAD_REQUEST",
        data: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.data = data
        self.headers = headers


class APIBadRequest(APIError):
    def __init__(
        self,
        message: str,
        error_code: str = "BAD_REQUEST",
        data: Any = None,
    ) -> None:
        super().__init__(message, status.HTTP_400_BAD_REQUEST, error_code, data)


class APIUnauthorized(APIError):
    def __init__(
        self,
        message: str,
        error_code: str = "UNAUTHORIZED",
        data: Any = None,
    ) -> None:
        super().__init__(message, status.HTTP_401_UNAUTHORIZED, error_code, data)


class APIForbidden(APIError):
    def __init__(
        self,
        message: str,
        error_code: str = "FORBIDDEN",
        data: Any = None,
    ) -> None:
        super().__init__(message, status.HTTP_403_FORBIDDEN, error_code, data)


class APINotFound(APIError):
    def __init__(
        self,
        message: str,
        error_code: str = "NOT_FOUND",
        data: Any = None,
    ) -> None:
        super().__init__(message, status.HTTP_404_NOT_FOUND, error_code, data)


class APIConflict(APIError):
    def __init__(
        self,
        message: str,
        error_code: str = "CONFLICT",
        data: Any = None,
    ) -> None:
        super().__init__(message, status.HTTP_409_CONFLICT, error_code, data)


class APIGone(APIError):
    def __init__(
        self,
        message: str,
        error_code: str = "GONE",
        data: Any = None,
    ) -> None:
        super().__init__(message, status.HTTP_410_GONE, error_code, data)


class APILocked(APIError):
    def __init__(
        self,
        message: str,
        error_code: str = "LOCKED",
        data: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=423,
            error_code=error_code,
            data=data,
            headers=headers or {"Cache-Control": "no-store"},
        )


class APIRateLimit(APIError):
    def __init__(
        self,
        message: str,
        retry_after: int = 60,
        error_code: str = "RATE_LIMITED",
    ) -> None:
        super().__init__(
            message,
            status.HTTP_429_TOO_MANY_REQUESTS,
            error_code,
            data={"retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )


class APIInternalServerError(APIError):
    def __init__(
        self,
        message: str = "An unexpected error occurred.",
        error_code: str = "INTERNAL_SERVER_ERROR",
    ) -> None:
        super().__init__(message, status.HTTP_500_INTERNAL_SERVER_ERROR, error_code)
