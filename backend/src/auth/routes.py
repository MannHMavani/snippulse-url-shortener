"""Authentication, password lifecycle, and scoped API key routes."""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from auth.dependencies import get_current_user, require_csrf
from auth.schemas import (
    ChangePasswordRequest,
    CreateApiKeyRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from auth.services import (
    change_user_password,
    complete_google_oauth,
    complete_password_reset,
    create_user_api_key,
    get_auth_providers,
    get_current_profile,
    issue_csrf_token_response,
    list_user_api_keys,
    login_user,
    logout_user,
    refresh_user_session,
    register_user,
    request_password_reset,
    revoke_user_api_key,
    start_google_oauth,
)
from core.config import settings
from core.database import get_async_db
from core.dependencies.rate_limit import rate_limit_auth
from core.models import User
from core.redis import get_redis
from core.response import APIResponse

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.get("/csrf", include_in_schema=settings.openapi_enabled)
async def get_csrf(request: Request) -> APIResponse:
    """Issue double-submit CSRF cookie and return token."""
    return issue_csrf_token_response(request)


@router.post(
    "/register",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth()), Depends(require_csrf)],
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Register a new account."""
    return await register_user(db, payload)


@router.post(
    "/login",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth()), Depends(require_csrf)],
)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Authenticate with email and password."""
    return await login_user(db, payload)


@router.post(
    "/refresh",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth()), Depends(require_csrf)],
)
async def refresh(
    request: Request,
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Rotate access and refresh cookies using valid refresh token."""
    return await refresh_user_session(db, request)


@router.post(
    "/logout",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf)],
)
async def logout(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Invalidate all active user sessions and clear cookies."""
    return await logout_user(db, current_user, redis_client=redis_client)


@router.get("/me", include_in_schema=settings.openapi_enabled)
async def me(current_user: User = Depends(get_current_user)) -> APIResponse:
    """Return authenticated user profile."""
    return get_current_profile(current_user)


@router.post(
    "/change-password",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth()), Depends(require_csrf)],
)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Change password and revoke prior sessions."""
    return await change_user_password(db, current_user, payload, redis_client=redis_client)


@router.post(
    "/forgot-password",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth()), Depends(require_csrf)],
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Request single-use password reset instructions."""
    return await request_password_reset(db, payload)


@router.post(
    "/reset-password",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth()), Depends(require_csrf)],
)
async def reset_password(
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Complete password reset using single-use token."""
    return await complete_password_reset(db, payload, redis_client=redis_client)


@router.get("/api-keys", include_in_schema=settings.openapi_enabled)
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """List personal scoped API keys."""
    return await list_user_api_keys(db, current_user.id)


@router.post(
    "/api-keys",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf)],
)
async def create_api_key(
    payload: CreateApiKeyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Create a scoped personal API key."""
    return await create_user_api_key(db, current_user.id, payload)


@router.delete(
    "/api-keys/{key_id}",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf)],
)
async def delete_api_key(
    key_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Revoke an owned API key."""
    return await revoke_user_api_key(db, current_user.id, key_id)


@router.get("/providers", include_in_schema=settings.openapi_enabled)
async def auth_providers() -> APIResponse:
    """List enabled social/OAuth login providers."""
    return get_auth_providers()


@router.get(
    "/google/login",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth())],
)
async def google_oauth_login(
    next_path: str | None = Query(default="/dashboard", alias="next"),
    redis_client=Depends(get_redis),
) -> RedirectResponse:
    """Initiate server-side Google OAuth 2.0 + PKCE login flow."""
    return await start_google_oauth(redis_client, next_path=next_path)


@router.get(
    "/google/callback",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_auth())],
)
async def google_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> RedirectResponse:
    """Complete Google OAuth callback and issue HttpOnly session cookies."""
    return await complete_google_oauth(
        db,
        redis_client,
        code=code,
        state=state,
        error=error,
    )
