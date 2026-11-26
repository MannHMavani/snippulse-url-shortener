"""ASGI middleware that enforces a maximum request body size.

Finding 6a: Without a hard body-size limit, oversized payloads (e.g. 2 MB) are fully
buffered in memory before Pydantic returns a 422.  This middleware intercepts the ASGI
receive channel and returns 413 as soon as the accumulated Content-Length or streamed
bytes exceed MAX_BODY_BYTES, preventing memory exhaustion before any application code runs.
"""

from typing import Any

MAX_BODY_BYTES: int = 512 * 1024  # 512 KB


class BodySizeLimitMiddleware:
    """Pure ASGI middleware — no Starlette/FastAPI base class needed."""

    def __init__(self, app: Any, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Fast-path: reject immediately if Content-Length header exceeds limit.
        headers = dict(scope.get("headers", []))
        content_length_raw = headers.get(b"content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw)
            except ValueError:
                content_length = 0
            if content_length > self.max_bytes:
                await self._reject(send)
                return

        # Slow-path: accumulate chunked body and reject once threshold exceeded.
        accumulated = 0

        async def _guarded_receive() -> Any:
            nonlocal accumulated
            message = await receive()
            if message["type"] == "http.request":
                accumulated += len(message.get("body", b""))
                if accumulated > self.max_bytes:
                    # Signal 413 and short-circuit further processing.
                    raise _BodyTooLargeError
            return message

        try:
            await self.app(scope, _guarded_receive, send)
        except _BodyTooLargeError:
            await self._reject(send)

    @staticmethod
    async def _reject(send: Any) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    [b"content-type", b"application/json"],
                    [b"content-length", b"49"],
                ],
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": b'{"detail":"Request body too large (max 512 KB)."}',
            }
        )


class _BodyTooLargeError(Exception):
    """Internal sentinel raised when body limit is exceeded during streaming."""
