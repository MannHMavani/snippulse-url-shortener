"""Async Redis client lifecycle and circuit-breaking cache helpers."""

import json
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import RedisError

from core.config import settings
from core.logging_config import Log

_redis_client: aioredis.Redis | None = None


async def init_redis_pool(redis_url: str | None = None) -> aioredis.Redis:
    """Initialize global async Redis client."""
    global _redis_client
    if _redis_client is not None:
        return _redis_client

    target_url = (redis_url or settings.REDIS_URL).strip()
    _redis_client = aioredis.from_url(
        target_url,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=2.0,
        socket_timeout=2.0,
    )
    try:
        await _redis_client.ping()
        Log.info("Redis client initialized and reachable.")
    except RedisError as exc:
        Log.warning(
            "Redis ping failed during startup; redirect cache will fall back to DB.",
            extra={"error": str(exc)},
        )
    return _redis_client


async def close_redis_pool() -> None:
    """Close active Redis client pool."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
        Log.info("Redis client closed.")


async def get_redis() -> aioredis.Redis | None:
    """FastAPI dependency returning active Redis client or None if uninitialized."""
    if _redis_client is None:
        return await init_redis_pool()
    return _redis_client


async def cache_get_json(redis_client: Any, key: str) -> dict[str, Any] | None:
    """Fetch JSON payload from Redis safely without crashing on transient errors."""
    if redis_client is None:
        return None
    try:
        raw = await redis_client.get(key)
        if not raw:
            return None
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except (RedisError, json.JSONDecodeError) as exc:
        Log.warning("Redis cache read failed", extra={"key": key, "error": str(exc)})
        return None


async def cache_set_json(
    redis_client: Any,
    key: str,
    payload: dict[str, Any],
    ttl_seconds: int,
) -> None:
    """Store JSON payload in Redis with positive TTL."""
    if redis_client is None or ttl_seconds <= 0:
        return
    try:
        await redis_client.set(key, json.dumps(payload), ex=ttl_seconds)
    except RedisError as exc:
        Log.warning("Redis cache write failed", extra={"key": key, "error": str(exc)})


async def cache_delete_key(redis_client: Any, key: str) -> None:
    """Invalidate a cached Redis key safely."""
    if redis_client is None:
        return
    try:
        await redis_client.delete(key)
    except RedisError as exc:
        Log.warning("Redis cache delete failed", extra={"key": key, "error": str(exc)})
