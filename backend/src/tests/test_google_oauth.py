"""Backend tests for Google OAuth 2.0 + PKCE login, signup, linking, and security guards."""

import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from auth import google_oauth
from core.config import settings
from core.models import User
from tests.conftest import FakeRedis, fetch_csrf_header


@pytest.mark.asyncio
async def test_auth_providers_and_google_login_pkce_flow(
    client: httpx.AsyncClient,
    fake_redis: FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Unconfigured state
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    prov = await client.get("/api/v1/auth/providers")
    assert prov.status_code == 200
    assert prov.json()["data"]["google_enabled"] is False

    unconf = await client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert unconf.status_code == 503

    # 2. Configured state initiates PKCE + Redis state + open-redirect protection
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret")

    prov_on = await client.get("/api/v1/auth/providers")
    assert prov_on.status_code == 200
    assert prov_on.json()["data"]["google_enabled"] is True

    start_resp = await client.get(
        "/api/v1/auth/google/login?next=https://evil.example/phish",
        follow_redirects=False,
    )
    assert start_resp.status_code == 302
    loc = start_resp.headers["location"]
    assert loc.startswith("https://accounts.google.com/o/oauth2/v2/auth?")

    qs = parse_qs(urlsplit(loc).query)
    assert qs["client_id"] == ["test-google-client-id"]
    assert qs["code_challenge_method"] == ["S256"]
    assert len(qs["code_challenge"][0]) >= 40
    state = qs["state"][0]

    stored_raw = await fake_redis.get(f"{google_oauth.OAUTH_STATE_PREFIX}{state}")
    assert stored_raw is not None
    stored = json.loads(stored_raw)
    assert stored["next"] == "/dashboard"
    assert len(stored["code_verifier"]) >= 40


@pytest.mark.asyncio
async def test_google_oauth_signup_passwordless_and_set_password(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret")

    async def _mock_exchange(code: str, code_verifier: str) -> google_oauth.GoogleUserInfo:
        assert code == "auth-code-123"
        assert len(code_verifier) >= 40
        return google_oauth.GoogleUserInfo(
            sub="google-sub-ada-001",
            email="ada.google@example.com",
            email_verified=True,
            full_name="Ada Lovelace",
        )

    monkeypatch.setattr(google_oauth, "exchange_google_code_for_userinfo", _mock_exchange)

    start_resp = await client.get(
        "/api/v1/auth/google/login?next=/dashboard/domains",
        follow_redirects=False,
    )
    state = parse_qs(urlsplit(start_resp.headers["location"]).query)["state"][0]

    cb_resp = await client.get(
        f"/api/v1/auth/google/callback?code=auth-code-123&state={state}",
        follow_redirects=False,
    )
    assert cb_resp.status_code == 302
    assert cb_resp.headers["location"].endswith("/dashboard/domains")
    assert settings.access_cookie_name in cb_resp.cookies
    assert settings.refresh_cookie_name in cb_resp.cookies
    assert settings.csrf_cookie_name in cb_resp.cookies

    # Replaying the same single-use state fails cleanly
    replay_resp = await client.get(
        f"/api/v1/auth/google/callback?code=auth-code-123&state={state}",
        follow_redirects=False,
    )
    assert replay_resp.status_code == 302
    assert "error=google_state_invalid" in replay_resp.headers["location"]

    # Profile reflects passwordless Google signup
    me_resp = await client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    profile = me_resp.json()["data"]
    assert profile["email"] == "ada.google@example.com"
    assert profile["full_name"] == "Ada Lovelace"
    assert profile["auth_provider"] == "google"
    assert profile["google_linked"] is True
    assert profile["has_password"] is False

    # Passwordless account rejects local password login attempts
    csrf_headers = await fetch_csrf_header(client)
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "ada.google@example.com", "password": "wrong-password-123"},
        headers=csrf_headers,
    )
    assert bad_login.status_code == 401

    # Google-only user can set an initial password without supplying current_password
    set_pw = await client.post(
        "/api/v1/auth/change-password",
        json={"new_password": "NewlyChosenStrongPass!987"},
        headers=csrf_headers,
    )
    assert set_pw.status_code == 200

    me_after = await client.get("/api/v1/auth/me")
    assert me_after.json()["data"]["has_password"] is True

    async with db_session_factory() as db:
        u = (
            await db.execute(select(User).where(User.email == "ada.google@example.com"))
        ).scalar_one()
        assert u.google_sub == "google-sub-ada-001"
        assert u.password_hash is not None


@pytest.mark.asyncio
async def test_google_oauth_linking_and_error_edges(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret")

    # Register existing local password user
    csrf = await fetch_csrf_header(client)
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "linked@example.com", "password": "LocalStrongPassword!123"},
        headers=csrf,
    )
    assert reg.status_code == 201
    csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    await client.post("/api/v1/auth/logout", headers=csrf)

    # 1. Cancelled consent redirects to /login?error=google_cancelled
    cancel_resp = await client.get(
        "/api/v1/auth/google/callback?error=access_denied",
        follow_redirects=False,
    )
    assert cancel_resp.status_code == 302
    assert "error=google_cancelled" in cancel_resp.headers["location"]

    # 2. Unverified Google email rejected
    async def _unverified(_code: str, _verifier: str) -> google_oauth.GoogleUserInfo:
        return google_oauth.GoogleUserInfo(
            sub="google-sub-unv",
            email="linked@example.com",
            email_verified=False,
        )

    monkeypatch.setattr(google_oauth, "exchange_google_code_for_userinfo", _unverified)
    s1 = parse_qs(
        urlsplit(
            (await client.get("/api/v1/auth/google/login", follow_redirects=False)).headers[
                "location"
            ]
        ).query
    )["state"][0]
    r1 = await client.get(
        f"/api/v1/auth/google/callback?code=c1&state={s1}",
        follow_redirects=False,
    )
    assert "error=google_unverified" in r1.headers["location"]

    # 3. Verified Google email auto-links existing local user and keeps password
    async def _verified_link(_code: str, _verifier: str) -> google_oauth.GoogleUserInfo:
        return google_oauth.GoogleUserInfo(
            sub="google-sub-linked-1",
            email="linked@example.com",
            email_verified=True,
            full_name="Linked User",
        )

    monkeypatch.setattr(google_oauth, "exchange_google_code_for_userinfo", _verified_link)
    s2 = parse_qs(
        urlsplit(
            (await client.get("/api/v1/auth/google/login", follow_redirects=False)).headers[
                "location"
            ]
        ).query
    )["state"][0]
    r2 = await client.get(
        f"/api/v1/auth/google/callback?code=c2&state={s2}",
        follow_redirects=False,
    )
    assert r2.status_code == 302
    assert r2.headers["location"].endswith("/dashboard")

    me = (await client.get("/api/v1/auth/me")).json()["data"]
    assert me["google_linked"] is True
    assert me["has_password"] is True
    assert me["full_name"] == "Linked User"

    # 4. Different google_sub for same email blocked as google_conflict
    async def _different_sub(_code: str, _verifier: str) -> google_oauth.GoogleUserInfo:
        return google_oauth.GoogleUserInfo(
            sub="google-sub-attacker",
            email="linked@example.com",
            email_verified=True,
        )

    monkeypatch.setattr(google_oauth, "exchange_google_code_for_userinfo", _different_sub)
    s3 = parse_qs(
        urlsplit(
            (await client.get("/api/v1/auth/google/login", follow_redirects=False)).headers[
                "location"
            ]
        ).query
    )["state"][0]
    r3 = await client.get(
        f"/api/v1/auth/google/callback?code=c3&state={s3}",
        follow_redirects=False,
    )
    assert "error=google_conflict" in r3.headers["location"]
