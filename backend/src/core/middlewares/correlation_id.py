"""Correlation ID middleware binding request trace IDs to logs and responses."""

import re
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from core.logging_config import correlation_id_ctx

_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9\-_]{1,64}$")


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Ensure every request has a sanitized correlation ID."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        incoming = request.headers.get("X-Request-ID", "").strip()
        cid = incoming if _SAFE_REQUEST_ID.match(incoming) else str(uuid.uuid4())
        token = correlation_id_ctx.set(cid)
        try:
            response = await call_next(request)
        finally:
            correlation_id_ctx.reset(token)

        response.headers["X-Request-ID"] = cid
        return response
