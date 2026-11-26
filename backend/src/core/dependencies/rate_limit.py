"""Redis sliding-window rate limiter dependency."""

import math
import time
import uuid
from collections.abc import Callable

from fastapi import Depends, Request
from redis.exceptions import RedisError

from core.config import settings
from core.constants.messages.validation_errors.common import MESSAGE_VALIDATION_RATE_LIMITED
from core.helpers.base import extract_client_ip
from core.logging_config import Log
from core.redis import get_redis
from core.response import APIRateLimit


def rate_limit(
    route_group: str,
    max_requests: int,
    window_seconds: int = 60,
    fail_closed: bool = False,
) -> Callable:
    """Create a FastAPI dependency enforcing sliding-window rate limits via Redis sorted sets."""

    async def _limiter(
        request: Request,
        redis_client=Depends(get_redis),
    ) -> None:
        if redis_client is None:
            if fail_closed:
                raise APIRateLimit(MESSAGE_VALIDATION_RATE_LIMITED, retry_after=window_seconds)
            return

        client_ip = extract_client_ip(request)
        key = f"rl:{route_group}:{client_ip}"
        now = time.time()
        window_start = now - window_seconds
        member = f"{now:.6f}:{uuid.uuid4().hex[:8]}"

        try:
            pipe = redis_client.pipeline(transaction=True)
            pipe.zremrangebyscore(key, 0, window_start)
            pipe.zcard(key)
            pipe.zadd(key, {member: now})
            pipe.expire(key, window_seconds + 5)
            results = await pipe.execute()
            current_count = int(results[1])

            if current_count >= max_requests:
                # Remove the speculative member we just added so blocked requests don't inflate TTL
                await redis_client.zrem(key, member)
                oldest = await redis_client.zrange(key, 0, 0, withscores=True)
                retry_after = window_seconds
                if oldest:
                    retry_after = max(1, math.ceil(window_seconds - (now - float(oldest[0][1]))))
                raise APIRateLimit(MESSAGE_VALIDATION_RATE_LIMITED, retry_after=retry_after)
        except APIRateLimit:
            raise
        except RedisError as exc:
            Log.warning(
                "Rate limiter Redis error",
                extra={"route_group": route_group, "error": str(exc)},
            )
            if fail_closed:
                raise APIRateLimit(
                    MESSAGE_VALIDATION_RATE_LIMITED,
                    retry_after=window_seconds,
                ) from exc

    return _limiter


def rate_limit_create() -> Callable:
    """Rate limiter for link creation endpoints."""
    return rate_limit("create_link", settings.RATE_LIMIT_CREATE_PER_MIN, 60)


def rate_limit_auth() -> Callable:
    """Rate limiter for authentication endpoints (fail-closed: denies on Redis outage)."""
    return rate_limit("auth", settings.RATE_LIMIT_AUTH_PER_MIN, 60, fail_closed=True)


def rate_limit_redirect() -> Callable:
    """Rate limiter for public redirect lookups."""
    return rate_limit("redirect", settings.RATE_LIMIT_REDIRECT_PER_MIN, 60)
