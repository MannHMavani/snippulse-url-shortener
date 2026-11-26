"""Authentication, Google OAuth 2.0, password lifecycle, and scoped API key services."""

import json
import secrets
from datetime import timedelta
from typing import Any
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth import google_oauth
from auth.dependencies import user_auth_cache_key
from auth.helpers import (
    clear_auth_cookies,
    serialize_user_profile,
    set_auth_cookies,
    set_csrf_cookie,
)
from auth.schemas import (
    ApiKeyResponse,
    AuthProvidersResponse,
    ChangePasswordRequest,
    CreateApiKeyRequest,
    CreatedApiKeyResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from core.config import settings
from core.constants.messages.success.auth import (
    MESSAGE_SUCCESS_API_KEY_CREATED,
    MESSAGE_SUCCESS_API_KEY_REVOKED,
    MESSAGE_SUCCESS_API_KEYS_FETCHED,
    MESSAGE_SUCCESS_AUTH_PROVIDERS_FETCHED,
    MESSAGE_SUCCESS_CSRF_ISSUED,
    MESSAGE_SUCCESS_LOGIN,
    MESSAGE_SUCCESS_LOGOUT,
    MESSAGE_SUCCESS_PASSWORD_CHANGED,
    MESSAGE_SUCCESS_PASSWORD_RESET,
    MESSAGE_SUCCESS_PROFILE_FETCHED,
    MESSAGE_SUCCESS_REGISTERED,
    MESSAGE_SUCCESS_RESET_EMAIL_SENT,
    MESSAGE_SUCCESS_TOKEN_REFRESHED,
)
from core.constants.messages.validation_errors.auth import (
    MESSAGE_ERROR_ACCOUNT_INACTIVE,
    MESSAGE_ERROR_API_KEY_NOT_FOUND,
    MESSAGE_ERROR_CURRENT_PASSWORD_INVALID,
    MESSAGE_ERROR_CURRENT_PASSWORD_REQUIRED,
    MESSAGE_ERROR_EMAIL_EXISTS,
    MESSAGE_ERROR_GOOGLE_NOT_CONFIGURED,
    MESSAGE_ERROR_INVALID_CREDENTIALS,
    MESSAGE_ERROR_INVALID_TOKEN,
    MESSAGE_ERROR_RESET_TOKEN_INVALID,
)
from core.constants.reserved_slugs import STRING_JSON
from core.helpers.base import ensure_utc, utc_now
from core.helpers.jwt import create_access_token, create_refresh_token, decode_token
from core.helpers.mailer import send_password_reset_email
from core.helpers.security import (
    DUMMY_PASSWORD_HASH,
    generate_csrf_token,
    hash_password,
    sha256_hex,
    validate_password_not_breached,
    verify_password,
)
from core.logging_config import Log
from core.models import ApiKey, PasswordResetToken, User
from core.redis import cache_delete_key
from core.response import (
    APIBadRequest,
    APIConflict,
    APIError,
    APIForbidden,
    APINotFound,
    APIResponse,
    APIUnauthorized,
)


def issue_csrf_token_response(request: Request) -> APIResponse:
    """Issue or preserve the double-submit CSRF token and cookie."""
    existing = request.cookies.get(settings.csrf_cookie_name)
    csrf_token = existing if existing and len(existing) >= 16 else generate_csrf_token()
    response = APIResponse(
        message=MESSAGE_SUCCESS_CSRF_ISSUED,
        data={"csrf_token": csrf_token},
    )
    set_csrf_cookie(response, csrf_token)
    return response


async def register_user(db: AsyncSession, payload: RegisterRequest) -> APIResponse:
    """Create a new user account with Argon2id hashing and HIBP check."""
    normalized_email = payload.email.strip().lower()
    await validate_password_not_breached(payload.password)

    existing_stmt = select(User.id).where(User.email == normalized_email)
    existing_result = await db.execute(existing_stmt)
    if existing_result.scalar_one_or_none() is not None:
        raise APIConflict(MESSAGE_ERROR_EMAIL_EXISTS, error_code="EMAIL_ALREADY_EXISTS")

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        is_active=True,
        token_version=1,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise APIConflict(MESSAGE_ERROR_EMAIL_EXISTS, error_code="EMAIL_ALREADY_EXISTS") from exc

    await db.refresh(user)
    Log.info("User registered", extra={"user_id": user.id})

    access_token = create_access_token(user.id, user.token_version)
    refresh_token = create_refresh_token(user.id, user.token_version)
    csrf_token = generate_csrf_token()

    response = APIResponse(
        message=MESSAGE_SUCCESS_REGISTERED,
        data=serialize_user_profile(user),
        status_code=201,
    )
    set_auth_cookies(response, access_token, refresh_token, csrf_token)
    return response


async def login_user(db: AsyncSession, payload: LoginRequest) -> APIResponse:
    """Authenticate user with constant-time Argon2id verification and issue cookies."""
    normalized_email = payload.email.strip().lower()
    stmt = select(User).where(User.email == normalized_email, User.deleted.is_not(True))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    has_local_pw = user is not None and bool(user.password_hash)
    hash_to_verify = (
        user.password_hash if has_local_pw and user is not None else DUMMY_PASSWORD_HASH
    )
    password_ok = verify_password(payload.password, hash_to_verify)

    if user is None or not has_local_pw or not password_ok:
        Log.warning("Failed login attempt")
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS")

    if not user.is_active:
        raise APIForbidden(MESSAGE_ERROR_ACCOUNT_INACTIVE, error_code="ACCOUNT_INACTIVE")

    access_token = create_access_token(user.id, user.token_version)
    refresh_token = create_refresh_token(user.id, user.token_version)
    csrf_token = generate_csrf_token()

    Log.info("User logged in", extra={"user_id": user.id})
    response = APIResponse(
        message=MESSAGE_SUCCESS_LOGIN,
        data=serialize_user_profile(user),
    )
    set_auth_cookies(response, access_token, refresh_token, csrf_token)
    return response


async def refresh_user_session(db: AsyncSession, request: Request) -> APIResponse:
    """Validate refresh cookie and token_version, rotating access & refresh cookies."""
    refresh_cookie = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_cookie:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="REFRESH_TOKEN_MISSING")

    payload = decode_token(refresh_cookie, expected_type="refresh")
    try:
        user_id = int(payload["sub"])
        token_ver = int(payload["ver"])
    except (KeyError, TypeError, ValueError) as exc:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="INVALID_TOKEN") from exc

    stmt = select(User).where(User.id == user_id, User.deleted.is_not(True))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    if user is None or not user.is_active or user.token_version != token_ver:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="TOKEN_REVOKED")

    access_token = create_access_token(user.id, user.token_version)
    refresh_token = create_refresh_token(user.id, user.token_version)
    csrf_token = request.cookies.get(settings.csrf_cookie_name) or generate_csrf_token()

    response = APIResponse(
        message=MESSAGE_SUCCESS_TOKEN_REFRESHED,
        data=serialize_user_profile(user),
    )
    set_auth_cookies(response, access_token, refresh_token, csrf_token)
    return response


async def logout_user(
    db: AsyncSession,
    current_user: User,
    redis_client: Any = None,
) -> APIResponse:
    """Revoke all active JWT sessions for the user and clear session cookies."""
    await db.execute(
        update(User)
        .where(User.id == current_user.id)
        .values(token_version=User.token_version + 1)
    )
    await db.commit()
    await cache_delete_key(redis_client, user_auth_cache_key(current_user.id))

    Log.info("User logged out and tokens revoked", extra={"user_id": current_user.id})
    response = APIResponse(message=MESSAGE_SUCCESS_LOGOUT, data=None)
    clear_auth_cookies(response)
    return response


def get_current_profile(current_user: User) -> APIResponse:
    """Return sanitized authenticated user profile."""
    return APIResponse(
        message=MESSAGE_SUCCESS_PROFILE_FETCHED,
        data=serialize_user_profile(current_user),
    )


async def change_user_password(
    db: AsyncSession,
    current_user: User,
    payload: ChangePasswordRequest,
    redis_client: Any = None,
) -> APIResponse:
    """Update or set password after verifying existing credentials (when present)."""
    db_user = (
        await db.execute(
            select(User).where(User.id == current_user.id, User.deleted.is_(False))
        )
    ).scalar_one_or_none()
    if db_user is None:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="USER_NOT_FOUND")

    if db_user.password_hash is not None:
        if not payload.current_password:
            raise APIBadRequest(
                MESSAGE_ERROR_CURRENT_PASSWORD_REQUIRED,
                error_code="CURRENT_PASSWORD_REQUIRED",
            )
        if not verify_password(payload.current_password, db_user.password_hash):
            raise APIBadRequest(
                MESSAGE_ERROR_CURRENT_PASSWORD_INVALID,
                error_code="CURRENT_PASSWORD_INVALID",
            )

    await validate_password_not_breached(payload.new_password)

    db_user.password_hash = hash_password(payload.new_password)
    db_user.token_version += 1
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    await cache_delete_key(redis_client, user_auth_cache_key(db_user.id))

    access_token = create_access_token(db_user.id, db_user.token_version)
    refresh_token = create_refresh_token(db_user.id, db_user.token_version)
    csrf_token = generate_csrf_token()

    Log.info("User password updated", extra={"user_id": db_user.id})
    response = APIResponse(message=MESSAGE_SUCCESS_PASSWORD_CHANGED, data=None)
    set_auth_cookies(response, access_token, refresh_token, csrf_token)
    return response


async def request_password_reset(db: AsyncSession, payload: ForgotPasswordRequest) -> APIResponse:
    """Issue a single-use password reset token without leaking account existence."""
    normalized_email = payload.email.strip().lower()
    stmt = select(User).where(
        User.email == normalized_email,
        User.deleted.is_not(True),
        User.is_active.is_(True),
    )
    user = (await db.execute(stmt)).scalar_one_or_none()

    if user is not None:
        raw_token = secrets.token_urlsafe(32)
        token_row = PasswordResetToken(
            user_id=user.id,
            token_hash=sha256_hex(raw_token),
            expires_at=utc_now() + timedelta(minutes=30),
        )
        db.add(token_row)
        await db.commit()
        await send_password_reset_email(user.email, raw_token)

    return APIResponse(message=MESSAGE_SUCCESS_RESET_EMAIL_SENT, data=None)


async def complete_password_reset(
    db: AsyncSession,
    payload: ResetPasswordRequest,
    redis_client: Any = None,
) -> APIResponse:
    """Validate single-use reset token, update password, and revoke active sessions."""
    now = utc_now()
    digest = sha256_hex(payload.token.strip())
    stmt = select(PasswordResetToken).where(
        PasswordResetToken.token_hash == digest,
        PasswordResetToken.used_at.is_(None),
    )
    token_row = (await db.execute(stmt)).scalar_one_or_none()
    if token_row is None:
        raise APIBadRequest(MESSAGE_ERROR_RESET_TOKEN_INVALID, error_code="INVALID_RESET_TOKEN")

    exp = ensure_utc(token_row.expires_at)
    if exp is None or exp <= now:
        raise APIBadRequest(MESSAGE_ERROR_RESET_TOKEN_INVALID, error_code="RESET_TOKEN_EXPIRED")

    user_stmt = select(User).where(
        User.id == token_row.user_id,
        User.deleted.is_not(True),
        User.is_active.is_(True),
    )
    user = (await db.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        raise APIBadRequest(MESSAGE_ERROR_RESET_TOKEN_INVALID, error_code="INVALID_RESET_TOKEN")

    await validate_password_not_breached(payload.new_password)

    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    token_row.used_at = now
    db.add(user)
    db.add(token_row)
    await db.commit()
    await cache_delete_key(redis_client, user_auth_cache_key(user.id))

    Log.info("User completed password reset", extra={"user_id": user.id})
    return APIResponse(message=MESSAGE_SUCCESS_PASSWORD_RESET, data=None)


def _serialize_api_key(key: ApiKey) -> ApiKeyResponse:
    return ApiKeyResponse(
        id=key.id,
        name=key.name,
        key_prefix=key.key_prefix,
        scopes=[s.strip() for s in key.scopes.split(",") if s.strip()],
        last_used_at=key.last_used_at,
        expires_at=key.expires_at,
        revoked=key.revoked,
        created_at=key.created_at,
    )


async def list_user_api_keys(db: AsyncSession, user_id: int) -> APIResponse:
    """List personal API keys owned by user_id."""
    stmt = (
        select(ApiKey)
        .where(ApiKey.user_id == user_id)
        .order_by(ApiKey.created_at.desc(), ApiKey.id.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    data = [_serialize_api_key(row).model_dump(mode=STRING_JSON) for row in rows]
    return APIResponse(message=MESSAGE_SUCCESS_API_KEYS_FETCHED, data=data)


async def create_user_api_key(
    db: AsyncSession,
    user_id: int,
    payload: CreateApiKeyRequest,
) -> APIResponse:
    """Create a scoped SHA-256 hashed personal API key, returning raw secret once."""
    unique_scopes = list(dict.fromkeys(payload.scopes))
    raw_secret = f"sp_live_{secrets.token_urlsafe(24)}"
    key_prefix = raw_secret[:16]
    expires_at = (
        utc_now() + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days is not None
        else None
    )

    api_key = ApiKey(
        user_id=user_id,
        name=payload.name.strip(),
        key_prefix=key_prefix,
        key_hash=sha256_hex(raw_secret),
        scopes=",".join(unique_scopes),
        expires_at=expires_at,
        revoked=False,
    )
    db.add(api_key)
    await db.commit()
    await db.refresh(api_key)

    Log.info("API key created", extra={"user_id": user_id, "api_key_id": api_key.id})
    created = CreatedApiKeyResponse(
        api_key=_serialize_api_key(api_key),
        raw_key=raw_secret,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_API_KEY_CREATED,
        data=created.model_dump(mode=STRING_JSON),
        status_code=201,
    )


async def revoke_user_api_key(db: AsyncSession, user_id: int, key_id: int) -> APIResponse:
    """Revoke an owned API key immediately."""
    stmt = select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == user_id)
    api_key = (await db.execute(stmt)).scalar_one_or_none()
    if api_key is None:
        raise APINotFound(MESSAGE_ERROR_API_KEY_NOT_FOUND, error_code="API_KEY_NOT_FOUND")

    api_key.revoked = True
    db.add(api_key)
    await db.commit()
    Log.info("API key revoked", extra={"user_id": user_id, "api_key_id": key_id})
    return APIResponse(message=MESSAGE_SUCCESS_API_KEY_REVOKED, data=None)


def get_auth_providers() -> APIResponse:
    """Return enabled authentication providers."""
    payload = AuthProvidersResponse(google_enabled=settings.google_oauth_enabled)
    return APIResponse(
        message=MESSAGE_SUCCESS_AUTH_PROVIDERS_FETCHED,
        data=payload.model_dump(mode=STRING_JSON),
    )


async def start_google_oauth(redis_client: Any, next_path: str | None = None) -> RedirectResponse:
    """Create PKCE/state in Redis and redirect user to Google OAuth consent screen."""
    if not settings.google_oauth_enabled:
        raise APIError(
            status_code=503,
            message=MESSAGE_ERROR_GOOGLE_NOT_CONFIGURED,
            error_code="GOOGLE_NOT_CONFIGURED",
        )
    if redis_client is None:
        raise APIError(
            status_code=503,
            message=MESSAGE_ERROR_GOOGLE_NOT_CONFIGURED,
            error_code="OAUTH_STORE_UNAVAILABLE",
        )

    state = secrets.token_urlsafe(32)
    code_verifier, code_challenge = google_oauth.generate_pkce_pair()
    safe_next = google_oauth.sanitize_next_path(next_path)

    state_payload = json.dumps({"code_verifier": code_verifier, "next": safe_next})
    await redis_client.set(
        f"{google_oauth.OAUTH_STATE_PREFIX}{state}",
        state_payload,
        ex=google_oauth.OAUTH_STATE_TTL_SECONDS,
    )

    authorize_url = google_oauth.build_google_authorize_url(state, code_challenge)
    return RedirectResponse(url=authorize_url, status_code=302)


def _login_error_redirect(error_code: str) -> RedirectResponse:
    base = settings.FRONTEND_URL.rstrip("/")
    return RedirectResponse(url=f"{base}/login?error={quote(error_code)}", status_code=302)


async def complete_google_oauth(
    db: AsyncSession,
    redis_client: Any,
    *,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    exchange_fn: google_oauth.GoogleExchangeFn | None = None,
) -> RedirectResponse:
    """Handle Google OAuth callback: verify state, exchange code, link/create User, set cookies."""
    if not settings.google_oauth_enabled:
        return _login_error_redirect("google_not_configured")

    if error:
        return _login_error_redirect("google_cancelled")

    if not code or not state or redis_client is None:
        return _login_error_redirect("google_state_invalid")

    state_key = f"{google_oauth.OAUTH_STATE_PREFIX}{state}"
    if hasattr(redis_client, "getdel"):
        raw_state = await redis_client.getdel(state_key)
    else:
        raw_state = await redis_client.get(state_key)
        if raw_state is not None:
            await redis_client.delete(state_key)

    if not raw_state:
        return _login_error_redirect("google_state_invalid")

    try:
        state_data = json.loads(raw_state)
        code_verifier = str(state_data["code_verifier"])
        next_path = google_oauth.sanitize_next_path(state_data.get("next"))
    except (ValueError, KeyError, TypeError):
        return _login_error_redirect("google_state_invalid")

    resolver = exchange_fn or google_oauth.exchange_google_code_for_userinfo
    try:
        userinfo = await resolver(code, code_verifier)
    except APIUnauthorized:
        return _login_error_redirect("google_failed")

    if not userinfo.email_verified:
        return _login_error_redirect("google_unverified")

    # Lookup by google_sub first, then auto-link by verified email
    sub_stmt = select(User).where(User.google_sub == userinfo.sub, User.deleted.is_not(True))
    user = (await db.execute(sub_stmt)).scalar_one_or_none()

    if user is None:
        email_stmt = select(User).where(User.email == userinfo.email, User.deleted.is_not(True))
        user = (await db.execute(email_stmt)).scalar_one_or_none()

        if user is not None:
            if user.google_sub and user.google_sub != userinfo.sub:
                Log.warning("Google sub mismatch for existing email", extra={"user_id": user.id})
                return _login_error_redirect("google_conflict")
            user.google_sub = userinfo.sub
            if not user.full_name and userinfo.full_name:
                user.full_name = userinfo.full_name
            db.add(user)
            await db.commit()
            await db.refresh(user)
            await cache_delete_key(redis_client, user_auth_cache_key(user.id))
            Log.info("Linked Google account to existing user", extra={"user_id": user.id})
        else:
            user = User(
                email=userinfo.email,
                password_hash=None,
                google_sub=userinfo.sub,
                auth_provider="google",
                full_name=userinfo.full_name,
                is_active=True,
                token_version=1,
            )
            db.add(user)
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                return _login_error_redirect("google_conflict")
            await db.refresh(user)
            Log.info("User signed up via Google OAuth", extra={"user_id": user.id})

    if not user.is_active:
        return _login_error_redirect("google_inactive")

    access_token = create_access_token(user.id, user.token_version)
    refresh_token = create_refresh_token(user.id, user.token_version)
    csrf_token = generate_csrf_token()

    target_url = f"{settings.FRONTEND_URL.rstrip('/')}{next_path}"
    response = RedirectResponse(url=target_url, status_code=302)
    set_auth_cookies(response, access_token, refresh_token, csrf_token)
    return response
