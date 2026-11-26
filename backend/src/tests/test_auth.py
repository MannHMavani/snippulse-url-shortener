"""Authentication, cookie hardening, CSRF, and JWT revocation tests."""

from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.config import settings
from core.helpers.jwt import decode_token
from core.models import User
from core.response import APIUnauthorized
from tests.conftest import fetch_csrf_header


@pytest.mark.asyncio
async def test_register_login_csrf_and_logout_revocation(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # State-changing POST without CSRF must be rejected
    no_csrf_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "correct horse battery staple!"},
    )
    assert no_csrf_resp.status_code == 403

    csrf_headers = await fetch_csrf_header(client)

    # Weak/short password rejected
    short_pw = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "short"},
        headers=csrf_headers,
    )
    assert short_pw.status_code == 422

    common_pw = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "password1234"},
        headers=csrf_headers,
    )
    assert common_pw.status_code == 400

    # Valid registration including special chars and spaces succeeds
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "Alice@Example.com", "password": "my !@# pass phrase 2026"},
        headers=csrf_headers,
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["data"]["email"] == "alice@example.com"

    # Verify HttpOnly cookies in Set-Cookie headers
    set_cookies = reg_resp.headers.get_list("set-cookie")
    access_cookie_header = next(
        h for h in set_cookies if h.startswith(f"{settings.access_cookie_name}=")
    )
    assert "httponly" in access_cookie_header.lower()
    assert "samesite=lax" in access_cookie_header.lower()
    assert reg_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert reg_resp.headers.get("Cache-Control") == "no-store"

    # Verify Argon2id hash stored in DB
    async with db_session_factory() as db:
        stmt = select(User).where(User.email == "alice@example.com")
        user = (await db.execute(stmt)).scalar_one()
        assert user.password_hash.startswith("$argon2id$")

    # Authenticated /me succeeds
    me_resp = await client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["email"] == "alice@example.com"

    # Capture access & refresh tokens prior to logout
    pre_logout_access = client.cookies.get(settings.access_cookie_name)
    pre_logout_refresh = client.cookies.get(settings.refresh_cookie_name)
    assert pre_logout_access and pre_logout_refresh

    # Logout increments token_version and clears cookies
    fresh_csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    logout_resp = await client.post("/api/v1/auth/logout", headers=fresh_csrf)
    assert logout_resp.status_code == 200

    # Old access token must be rejected immediately via token_version check
    client.cookies.set(settings.access_cookie_name, pre_logout_access)
    client.cookies.set(settings.refresh_cookie_name, pre_logout_refresh)
    revoked_me = await client.get("/api/v1/auth/me")
    assert revoked_me.status_code == 401

    csrf_again = await fetch_csrf_header(client)
    revoked_refresh = await client.post("/api/v1/auth/refresh", headers=csrf_again)
    assert revoked_refresh.status_code == 401


@pytest.mark.asyncio
async def test_login_and_refresh_rotation(client: httpx.AsyncClient) -> None:
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": "super-secret-phrase-99"},
        headers=csrf,
    )

    # Wrong password rejected
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "wrong-password-123"},
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    good_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "super-secret-phrase-99"},
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert good_login.status_code == 200

    # Refresh succeeds
    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert refresh_resp.status_code == 200


def test_jwt_rejects_none_alg_and_expired_tokens() -> None:
    none_token = jwt.encode(
        {
            "sub": "1",
            "ver": 1,
            "type": "access",
            "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
            "jti": "abc",
        },
        "",
        algorithm="none",
    )
    with pytest.raises(APIUnauthorized):
        decode_token(none_token, expected_type="access")

    expired_token = jwt.encode(
        {
            "sub": "1",
            "ver": 1,
            "type": "access",
            "exp": int((datetime.now(UTC) - timedelta(minutes=1)).timestamp()),
            "jti": "xyz",
        },
        settings.get_jwt_secret(),
        algorithm="HS256",
    )
    with pytest.raises(APIUnauthorized):
        decode_token(expired_token, expected_type="access")
