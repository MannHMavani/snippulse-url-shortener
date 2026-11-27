"""FastAPI authentication, CSRF, and scoped API key dependencies."""

import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.constants.messages.validation_errors.admin import (
    MESSAGE_ERROR_ADMIN_REQUIRED,
)
from core.constants.messages.validation_errors.auth import (
    MESSAGE_ERROR_ACCOUNT_INACTIVE,
    MESSAGE_ERROR_API_KEY_INVALID,
    MESSAGE_ERROR_API_KEY_SCOPE,
    MESSAGE_ERROR_CSRF_FAILED,
    MESSAGE_ERROR_INVALID_TOKEN,
    MESSAGE_ERROR_UNAUTHORIZED,
)
from core.database import get_async_db
from core.helpers.base import ensure_utc, utc_now
from core.helpers.jwt import decode_token
from core.helpers.security import sha256_hex, verify_csrf_tokens
from core.logging_config import Log
from core.models import ApiKey, User
from core.redis import cache_get_json, cache_set_json, get_redis
from core.response import APIForbidden, APIUnauthorized

_USER_AUTH_CACHE_TTL_SECONDS = 60
_LOCAL_USER_CACHE_TTL_SECONDS = 15.0
_local_user_cache: dict[int, tuple[float, dict[str, Any]]] = {}


def user_auth_cache_key(user_id: int) -> str:
    """Return Redis cache key for lightweight user auth validation snapshot."""
    return f"auth:user:{user_id}"


def _serialize_cached_user(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "auth_provider": user.auth_provider,
        "google_sub": user.google_sub,
        "has_password": bool(user.password_hash),
        "is_active": user.is_active,
        "is_admin": user.is_admin,
        "token_version": user.token_version,
        "created_at": user.created_at.isoformat(),
    }


def _hydrate_cached_user(data: dict[str, Any]) -> User:
    return User(
        id=int(data["id"]),
        email=str(data["email"]),
        full_name=data.get("full_name"),
        auth_provider=str(data.get("auth_provider") or "local"),
        google_sub=data.get("google_sub"),
        password_hash="__cached__" if data.get("has_password") else None,
        is_active=bool(data.get("is_active", True)),
        is_admin=bool(data.get("is_admin", False)),
        token_version=int(data["token_version"]),
        deleted=False,
        created_at=ensure_utc(datetime.fromisoformat(str(data["created_at"]))) or utc_now(),
    )


async def _load_user_from_token(
    token: str,
    db: AsyncSession,
    redis_client: Any = None,
) -> User:
    """Decode access JWT and validate active user status and token_version."""
    payload = decode_token(token, expected_type="access")
    try:
        user_id = int(payload["sub"])
        token_ver = int(payload["ver"])
    except (KeyError, TypeError, ValueError) as exc:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="INVALID_TOKEN") from exc

    use_cache = redis_client is not None and settings.ENVIRONMENT != "test"
    cache_key = user_auth_cache_key(user_id)
    if use_cache:
        now_mono = time.monotonic()
        local_entry = _local_user_cache.get(user_id)
        if local_entry is not None and local_entry[0] > now_mono:
            cached = local_entry[1]
        else:
            cached = await cache_get_json(redis_client, cache_key)
            if cached is not None:
                if len(_local_user_cache) >= 256:
                    _local_user_cache.clear()
                _local_user_cache[user_id] = (now_mono + _LOCAL_USER_CACHE_TTL_SECONDS, cached)
        if cached is not None:
            try:
                user = _hydrate_cached_user(cached)
            except (KeyError, ValueError, TypeError):
                user = None
            if user is not None:
                if not user.is_active:
                    raise APIForbidden(
                        MESSAGE_ERROR_ACCOUNT_INACTIVE,
                        error_code="ACCOUNT_INACTIVE",
                    )
                if user.token_version != token_ver:
                    _local_user_cache.pop(user_id, None)
                    raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="TOKEN_REVOKED")
                return user

    stmt = select(User).where(User.id == user_id, User.deleted.is_(False))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    if user is None:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="USER_NOT_FOUND")
    if use_cache:
        serialized = _serialize_cached_user(user)
        if len(_local_user_cache) >= 256:
            _local_user_cache.clear()
        _local_user_cache[user_id] = (
            time.monotonic() + _LOCAL_USER_CACHE_TTL_SECONDS,
            serialized,
        )
        await cache_set_json(
            redis_client,
            cache_key,
            serialized,
            _USER_AUTH_CACHE_TTL_SECONDS,
        )
    if not user.is_active:
        raise APIForbidden(MESSAGE_ERROR_ACCOUNT_INACTIVE, error_code="ACCOUNT_INACTIVE")
    if user.token_version != token_ver:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="TOKEN_REVOKED")
    return user


def _extract_raw_api_key(request: Request) -> str | None:
    """Extract API key from X-API-Key or Bearer authorization header."""
    x_key = request.headers.get("X-API-Key", "").strip()
    if x_key:
        return x_key
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        candidate = auth_header[7:].strip()
        if candidate.startswith("sp_live_"):
            return candidate
    return None


async def _load_user_from_api_key(
    raw_key: str,
    db: AsyncSession,
    required_scope: str | None = None,
) -> User:
    """Validate SHA-256 hashed API key, expiration, revocation, and scope."""
    digest = sha256_hex(raw_key)
    stmt = select(ApiKey).where(ApiKey.key_hash == digest)
    api_key = (await db.execute(stmt)).scalar_one_or_none()
    if api_key is None or api_key.revoked:
        raise APIUnauthorized(MESSAGE_ERROR_API_KEY_INVALID, error_code="INVALID_API_KEY")

    exp = ensure_utc(api_key.expires_at)
    if exp is not None and exp <= utc_now():
        raise APIUnauthorized(MESSAGE_ERROR_API_KEY_INVALID, error_code="API_KEY_EXPIRED")

    scopes = {s.strip() for s in api_key.scopes.split(",") if s.strip()}
    if required_scope and required_scope not in scopes:
        raise APIForbidden(MESSAGE_ERROR_API_KEY_SCOPE, error_code="INSUFFICIENT_SCOPE")

    user_stmt = select(User).where(User.id == api_key.user_id, User.deleted.is_not(True))
    user = (await db.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        raise APIUnauthorized(MESSAGE_ERROR_API_KEY_INVALID, error_code="USER_NOT_FOUND")
    if not user.is_active:
        raise APIForbidden(MESSAGE_ERROR_ACCOUNT_INACTIVE, error_code="ACCOUNT_INACTIVE")

    # Finding 5: throttle last_used_at write to once every 60 s to cut write contention
    # under high concurrency (50 concurrent API-key reads were each issuing a blocking UPDATE).
    _LAST_USED_THROTTLE = timedelta(seconds=60)
    now_dt = utc_now()
    stale = api_key.last_used_at is None or (
        ensure_utc(api_key.last_used_at) < now_dt - _LAST_USED_THROTTLE
    )
    if stale:
        api_key.last_used_at = now_dt
        db.add(api_key)
        await db.commit()
    return user


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    redis_client: Any = Depends(get_redis),
) -> User:
    """Require an authenticated user from the HttpOnly access cookie."""
    token = request.cookies.get(settings.access_cookie_name)
    if not token:
        raise APIUnauthorized(MESSAGE_ERROR_UNAUTHORIZED, error_code="AUTHENTICATION_REQUIRED")
    return await _load_user_from_token(token, db, redis_client=redis_client)


def require_user_or_api_key(required_scope: str) -> Callable:
    """Authenticate via scoped API key header or HttpOnly session cookie."""

    async def _dependency(
        request: Request,
        db: AsyncSession = Depends(get_async_db),
        redis_client: Any = Depends(get_redis),
    ) -> User:
        raw_key = _extract_raw_api_key(request)
        if raw_key is not None:
            return await _load_user_from_api_key(raw_key, db, required_scope=required_scope)
        token = request.cookies.get(settings.access_cookie_name)
        if not token:
            raise APIUnauthorized(MESSAGE_ERROR_UNAUTHORIZED, error_code="AUTHENTICATION_REQUIRED")
        return await _load_user_from_token(token, db, redis_client=redis_client)

    return _dependency


async def get_optional_user(
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    redis_client: Any = Depends(get_redis),
) -> User | None:
    """Return authenticated user via API key or access cookie; None for guests.

    Finding 3: If the access cookie contains an expired/invalid JWT, silently fall back to
    anonymous (None) rather than raising 401. This prevents stale browser cookies from
    blocking anonymous link creation on a public endpoint.
    """
    raw_key = _extract_raw_api_key(request)
    if raw_key is not None:
        return await _load_user_from_api_key(raw_key, db, required_scope="links:write")
    token = request.cookies.get(settings.access_cookie_name)
    if not token:
        return None
    try:
        return await _load_user_from_token(token, db, redis_client=redis_client)
    except (APIUnauthorized, APIForbidden):
        # Stale / revoked cookie — treat caller as anonymous guest.
        Log.info("Stale access cookie ignored; treating request as anonymous")
        return None


async def require_csrf(request: Request) -> None:
    """Enforce double-submit CSRF cookie vs X-CSRF-Token header validation."""
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("X-CSRF-Token")
    if not verify_csrf_tokens(cookie_token, header_token):
        raise APIForbidden(MESSAGE_ERROR_CSRF_FAILED, error_code="CSRF_VALIDATION_FAILED")


async def require_csrf_unless_api_key(request: Request) -> None:
    """Enforce CSRF for cookie/browser callers; allow non-cookie API-key callers."""
    if _extract_raw_api_key(request) is not None:
        return
    await require_csrf(request)


async def require_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Require an authenticated administrator via the HttpOnly access cookie.

    Personal API keys cannot satisfy this dependency because get_current_user
    strictly inspects the HttpOnly access cookie.
    """
    if not current_user.is_admin:
        raise APIForbidden(MESSAGE_ERROR_ADMIN_REQUIRED, error_code="ADMIN_REQUIRED")
    return current_user

