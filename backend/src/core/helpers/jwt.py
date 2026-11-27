"""JWT creation and verification strictly enforcing HS256 and expiration claims."""

import secrets
from datetime import timedelta
from typing import Any, Literal

import jwt
from jwt import InvalidTokenError

from core.config import settings
from core.constants.messages.validation_errors.auth import MESSAGE_ERROR_INVALID_TOKEN
from core.helpers.base import utc_now
from core.response import APIUnauthorized

JWT_ALGORITHM = "HS256"


def create_access_token(user_id: int, token_version: int) -> str:
    """Issue short-lived access JWT with explicit expiration and token version."""
    now = utc_now()
    expires = now + timedelta(minutes=settings.JWT_ACCESS_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, settings.get_jwt_secret(), algorithm=JWT_ALGORITHM)


def create_refresh_token(user_id: int, token_version: int) -> str:
    """Issue refresh JWT bound to user's token_version for instant logout revocation."""
    now = utc_now()
    expires = now + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, settings.get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_token(
    token: str,
    expected_type: Literal["access", "refresh"],
) -> dict[str, Any]:
    """Verify JWT signature with hardcoded HS256 algorithm and validate claims."""
    if not token:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="INVALID_TOKEN")

    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != JWT_ALGORITHM:
            raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="INVALID_TOKEN_ALG")

        payload = jwt.decode(
            token,
            settings.get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub", "type", "ver", "jti"]},
        )
    except InvalidTokenError as exc:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="INVALID_TOKEN") from exc

    if payload.get("type") != expected_type:
        raise APIUnauthorized(MESSAGE_ERROR_INVALID_TOKEN, error_code="INVALID_TOKEN_TYPE")

    return payload


def create_link_unlock_token(
    short_url_id: int,
    password_version: int,
    ttl_seconds: int = 3600,
) -> str:
    """Issue short-lived HS256 JWT authorizing access to a single password-protected link."""
    now = utc_now()
    expires = now + timedelta(seconds=ttl_seconds)
    payload = {
        "sub": str(short_url_id),
        "ver": password_version,
        "type": "link_unlock",
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, settings.get_jwt_secret(), algorithm=JWT_ALGORITHM)


def verify_link_unlock_token(
    token: str,
    short_url_id: int,
    password_version: int,
) -> bool:
    """Return True strictly if token is valid, unexpired, and matches link ID & password version."""
    if not token:
        return False
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != JWT_ALGORITHM:
            return False
        payload = jwt.decode(
            token,
            settings.get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub", "type", "ver", "jti"]},
        )
        return (
            payload.get("type") == "link_unlock"
            and payload.get("sub") == str(short_url_id)
            and payload.get("ver") == password_version
        )
    except Exception:
        return False

