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


async def cache_get_many_json(
    redis_client: Any,
    keys: list[str],
) -> list[dict[str, Any] | None]:
    """Fetch multiple JSON payloads in one round-trip using MGET when available."""
    if redis_client is None or not keys:
        return [None for _ in keys]
    try:
        if hasattr(redis_client, "mget"):
            raw_values = await redis_client.mget(keys)
        else:
            raw_values = [await redis_client.get(k) for k in keys]
    except RedisError as exc:
        Log.warning("Redis batch read failed", extra={"keys": keys, "error": str(exc)})
        return [None for _ in keys]

    parsed_items: list[dict[str, Any] | None] = []
    for raw in raw_values:
        if not raw:
            parsed_items.append(None)
            continue
        try:
            parsed = json.loads(raw)
            parsed_items.append(parsed if isinstance(parsed, dict) else None)
        except json.JSONDecodeError:
            parsed_items.append(None)
    return parsed_items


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


async def get_cache_version(redis_client: Any, key: str) -> str:
    """Read an integer cache-busting version token without crashing on Redis failure."""
    if redis_client is None:
        return "0"
    try:
        raw = await redis_client.get(key)
        return str(raw) if raw is not None else "0"
    except RedisError as exc:
        Log.warning("Redis version read failed", extra={"key": key, "error": str(exc)})
        return "0"


async def bump_cache_version(redis_client: Any, key: str, ttl_seconds: int = 86400) -> None:
    """Atomically increment a cache-busting version key (falls back to delete on stubs)."""
    if redis_client is None:
        return
    try:
        if hasattr(redis_client, "incr"):
            await redis_client.incr(key)
            if hasattr(redis_client, "expire"):
                await redis_client.expire(key, ttl_seconds)
        else:
            await redis_client.delete(key)
    except RedisError as exc:
        Log.warning("Redis version bump failed", extra={"key": key, "error": str(exc)})
