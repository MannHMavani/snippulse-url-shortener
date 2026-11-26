"""Request timeout middleware preventing slowloris/hung handler exhaustion."""

import asyncio

from fastapi import status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from core.config import settings
from core.constants.messages.server_errors.common import MESSAGE_SERVER_REQUEST_TIMEOUT
from core.logging_config import Log

_STREAMING_PATH_SUFFIXES = ("/analytics/live",)


class RequestTimeoutMiddleware(BaseHTTPMiddleware):
    """Enforce an upper execution time limit per HTTP request."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        if request.url.path.endswith(_STREAMING_PATH_SUFFIXES):
            return await call_next(request)

        try:
            return await asyncio.wait_for(
                call_next(request),
                timeout=settings.REQUEST_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            Log.warning(
                "Request timed out",
                extra={"method": request.method, "path": request.url.path},
            )
            return JSONResponse(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                content={
                    "success": False,
                    "message": MESSAGE_SERVER_REQUEST_TIMEOUT,
                    "error_code": "REQUEST_TIMEOUT",
                    "data": None,
                },
            )
