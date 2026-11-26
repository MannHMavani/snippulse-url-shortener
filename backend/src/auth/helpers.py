"""Cookie management helpers for HttpOnly JWT and double-submit CSRF tokens."""

from typing import Any

from fastapi import Response

from auth.schemas import UserProfileResponse
from core.config import settings
from core.constants.reserved_slugs import STRING_JSON
from core.models import User


def serialize_user_profile(user: User) -> dict[str, Any]:
    """Serialize User ORM entity into sanitized UserProfileResponse dict."""
    model = UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        auth_provider=user.auth_provider,
        google_linked=bool(user.google_sub),
        has_password=bool(user.password_hash),
        is_admin=user.is_admin,
        created_at=user.created_at,
    )
    return model.model_dump(mode=STRING_JSON)


def set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
) -> None:
    """Attach hardened access, refresh, and CSRF cookies to a response.

    Note: In HTTPS/production environments `settings.cookie_secure` enforces Secure=True
    and the `__Host-` prefix with Path='/' and no Domain attribute.
    # TODO(security): Add OAuth2 social login (OIDC) and MFA/TOTP verification flows.
    """
    common_kwargs = {
        "secure": settings.cookie_secure,
        "samesite": settings.COOKIE_SAMESITE,
        "path": "/",
    }

    response.set_cookie(
        key=settings.access_cookie_name,
        value=access_token,
        httponly=True,
        max_age=settings.JWT_ACCESS_EXPIRE_MINUTES * 60,
        **common_kwargs,
    )
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        max_age=settings.JWT_REFRESH_EXPIRE_DAYS * 86400,
        **common_kwargs,
    )
    set_csrf_cookie(response, csrf_token)


def set_csrf_cookie(response: Response, csrf_token: str) -> None:
    """Set double-submit CSRF cookie readable by same-origin client scripts."""
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
        max_age=settings.JWT_REFRESH_EXPIRE_DAYS * 86400,
    )


def clear_auth_cookies(response: Response) -> None:
    """Clear all authentication and CSRF cookies on logout."""
    for cookie_name in (
        settings.access_cookie_name,
        settings.refresh_cookie_name,
        settings.csrf_cookie_name,
    ):
        response.delete_cookie(
            key=cookie_name,
            path="/",
            secure=settings.cookie_secure,
            samesite=settings.COOKIE_SAMESITE,
        )
