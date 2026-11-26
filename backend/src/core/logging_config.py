"""Structured logging with correlation ID propagation and sensitive field redaction."""

import contextvars
import logging
import re
import sys
from typing import Any

correlation_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id",
    default="-",
)

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "csrf_token",
        "secret",
        "jwt_secret_key",
        "ip_hash_secret",
        "authorization",
        "cookie",
        "set-cookie",
        "x-csrf-token",
    }
)

_SENSITIVE_PATTERN = re.compile(
    r"(bearer\s+[a-zA-Z0-9\-._~+/]+=*|eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+)",
    re.IGNORECASE,
)


def _scrub_value(key: str, value: Any) -> Any:
    """Redact sensitive keys or JWT/Bearer token patterns before logging."""
    lowered = key.lower()
    if any(sensitive in lowered for sensitive in _SENSITIVE_KEYS):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): _scrub_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub_value(key, item) for item in value]
    if isinstance(value, str):
        return _SENSITIVE_PATTERN.sub("[REDACTED_TOKEN]", value)
    return value


class _CorrelationFilter(logging.Filter):
    """Attach active request correlation_id and scrub extra payload fields."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_ctx.get("-")
        if isinstance(record.msg, str):
            record.msg = _SENSITIVE_PATTERN.sub("[REDACTED_TOKEN]", record.msg)
        if record.args and isinstance(record.args, tuple):
            record.args = tuple(
                _scrub_value("arg", arg) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True


def _build_logger() -> logging.Logger:
    logger = logging.getLogger("url_shortener")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | cid=%(correlation_id)s | %(message)s"
    )
    handler.setFormatter(formatter)
    handler.addFilter(_CorrelationFilter())
    logger.addHandler(handler)
    logger.propagate = False
    return logger


class StructuredLogger:
    """Wrapper matching Ax-Stitch `Log.info` / `Log.error` interface."""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def _format_extra(self, message: str, extra: dict[str, Any] | None) -> str:
        if not extra:
            return message
        safe_extra = _scrub_value("extra", extra)
        serialized = " ".join(f"{k}={v!r}" for k, v in safe_extra.items())
        return f"{message} | {serialized}"

    def debug(
        self,
        message: str,
        *args: Any,
        extra: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._logger.debug(self._format_extra(message, extra), *args, **kwargs)

    def info(
        self,
        message: str,
        *args: Any,
        extra: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._logger.info(self._format_extra(message, extra), *args, **kwargs)

    def warning(
        self,
        message: str,
        *args: Any,
        extra: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._logger.warning(self._format_extra(message, extra), *args, **kwargs)

    def error(
        self,
        message: str,
        *args: Any,
        extra: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._logger.error(self._format_extra(message, extra), *args, **kwargs)


Log = StructuredLogger(_build_logger())
