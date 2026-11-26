"""Google OAuth 2.0 + PKCE helpers and server-side token/userinfo exchange."""

import base64
import hashlib
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from core.config import settings
from core.constants.messages.validation_errors.auth import (
    MESSAGE_ERROR_GOOGLE_EXCHANGE_FAILED,
)
from core.logging_config import Log
from core.response import APIUnauthorized

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
OAUTH_STATE_PREFIX = "oauth:google:state:"
OAUTH_STATE_TTL_SECONDS = 600


@dataclass(frozen=True)
class GoogleUserInfo:
    """Verified identity claims fetched from Google OpenID Connect UserInfo."""

    sub: str
    email: str
    email_verified: bool
    full_name: str | None = None


GoogleExchangeFn = Callable[[str, str], Awaitable[GoogleUserInfo]]


def generate_pkce_pair() -> tuple[str, str]:
    """Generate a high-entropy PKCE verifier and S256 challenge."""
    code_verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return code_verifier, code_challenge


def sanitize_next_path(next_path: str | None) -> str:
    """Allow only safe same-origin relative redirect targets."""
    if not next_path:
        return "/dashboard"
    candidate = next_path.strip()
    if (
        not candidate.startswith("/")
        or candidate.startswith("//")
        or "\\" in candidate
        or "\r" in candidate
        or "\n" in candidate
    ):
        return "/dashboard"
    return candidate[:500]


def build_google_authorize_url(state: str, code_challenge: str) -> str:
    """Build the Google OAuth 2.0 authorization endpoint URL with PKCE."""
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_google_code_for_userinfo(
    code: str,
    code_verifier: str,
) -> GoogleUserInfo:
    """Exchange authorization code + PKCE verifier directly with Google and fetch userinfo."""
    token_payload = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
        "redirect_uri": settings.google_redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            token_resp = await client.post(
                GOOGLE_TOKEN_URL,
                data=token_payload,
                headers={"Accept": "application/json"},
            )
            if token_resp.status_code != 200:
                Log.warning(
                    "Google token exchange returned non-200",
                    extra={"status": token_resp.status_code},
                )
                raise APIUnauthorized(
                    MESSAGE_ERROR_GOOGLE_EXCHANGE_FAILED,
                    error_code="GOOGLE_EXCHANGE_FAILED",
                )

            token_json = token_resp.json()
            access_token = token_json.get("access_token")
            if not isinstance(access_token, str) or not access_token:
                raise APIUnauthorized(
                    MESSAGE_ERROR_GOOGLE_EXCHANGE_FAILED,
                    error_code="GOOGLE_TOKEN_MISSING",
                )

            info_resp = await client.get(
                GOOGLE_USERINFO_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
            )
            if info_resp.status_code != 200:
                Log.warning(
                    "Google userinfo request returned non-200",
                    extra={"status": info_resp.status_code},
                )
                raise APIUnauthorized(
                    MESSAGE_ERROR_GOOGLE_EXCHANGE_FAILED,
                    error_code="GOOGLE_USERINFO_FAILED",
                )

            info_json = info_resp.json()
    except APIUnauthorized:
        raise
    except httpx.HTTPError as exc:
        Log.warning("Google OAuth HTTP error", extra={"error": type(exc).__name__})
        raise APIUnauthorized(
            MESSAGE_ERROR_GOOGLE_EXCHANGE_FAILED,
            error_code="GOOGLE_HTTP_ERROR",
        ) from exc

    sub = str(info_json.get("sub") or "").strip()
    email = str(info_json.get("email") or "").strip().lower()
    email_verified = info_json.get("email_verified") is True
    raw_name = info_json.get("name")
    full_name = (
        str(raw_name).strip()[:120]
        if isinstance(raw_name, str) and raw_name.strip()
        else None
    )

    if not sub or not email:
        raise APIUnauthorized(
            MESSAGE_ERROR_GOOGLE_EXCHANGE_FAILED,
            error_code="GOOGLE_CLAIMS_MISSING",
        )

    return GoogleUserInfo(
        sub=sub,
        email=email,
        email_verified=email_verified,
        full_name=full_name,
    )
