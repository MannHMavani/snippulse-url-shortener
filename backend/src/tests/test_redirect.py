"""Redirect 302, Redis caching/invalidation, expiration, and max_clicks concurrency tests."""

import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.config import settings
from core.helpers.base import utc_now
from core.models import ShortUrl, UrlClick
from tests.conftest import FakeRedis, fetch_csrf_header


@pytest.mark.asyncio
async def test_redirect_caching_invalidation_and_background_click(
    client: httpx.AsyncClient,
    fake_redis: FakeRedis,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "redir@example.com", "password": "redirect-test-password"},
        headers=csrf,
    )
    csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/v1", "custom_alias": "promo-1"},
        headers=csrf,
    )
    link_id = created.json()["data"]["id"]

    # First redirect populates Redis cache and persists background click
    r1 = await client.get(
        "/promo-1",
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/126.0.0.0",
            "Referer": "https://news.ycombinator.com/item?id=123&token=secret",
        },
        follow_redirects=False,
    )
    assert r1.status_code == 302
    assert r1.headers["location"] == "https://example.com/v1"
    assert r1.headers["cache-control"] == "no-store"
    assert "link:promo-1" in fake_redis.kv

    async with db_session_factory() as db:
        clicks = (await db.execute(select(UrlClick))).scalars().all()
        assert len(clicks) == 1
        assert clicks[0].referrer_domain == "news.ycombinator.com"
        assert clicks[0].browser != "Unknown"

    # Edit destination URL -> invalidates cache -> next redirect points to v2
    patch_resp = await client.patch(
        f"/api/v1/links/{link_id}",
        json={"original_url": "https://example.com/v2"},
        headers=csrf,
    )
    assert patch_resp.status_code == 200
    assert "link:promo-1" not in fake_redis.kv

    r2 = await client.get("/promo-1", follow_redirects=False)
    assert r2.status_code == 302
    assert r2.headers["location"] == "https://example.com/v2"

    # Pause link -> returns 410 Gone with reason=paused
    pause_resp = await client.patch(
        f"/api/v1/links/{link_id}",
        json={"is_active": False},
        headers=csrf,
    )
    assert pause_resp.status_code == 200
    r_paused = await client.get("/promo-1", follow_redirects=False)
    assert r_paused.status_code == 410
    assert r_paused.json()["data"]["reason"] == "paused"

    # Delete link -> returns 404
    del_resp = await client.delete(f"/api/v1/links/{link_id}", headers=csrf)
    assert del_resp.status_code == 200
    r_deleted = await client.get("/promo-1", follow_redirects=False)
    assert r_deleted.status_code == 404


@pytest.mark.asyncio
async def test_max_clicks_atomic_limit_and_expiration(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "caps@example.com", "password": "caps-test-password-123"},
        headers=csrf,
    )
    csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/limited", "max_clicks": 2},
        headers=csrf,
    )
    short_code = created.json()["data"]["short_code"]

    # Fire 5 concurrent redirects; strictly 2 may succeed (302) and 3 must fail (410)
    responses = await asyncio.gather(
        *[client.get(f"/{short_code}", follow_redirects=False) for _ in range(5)]
    )
    statuses = sorted(r.status_code for r in responses)
    assert statuses == [302, 302, 410, 410, 410]

    # Expired link check
    exp_created = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/exp",
            "expires_at": (utc_now() + timedelta(hours=1)).isoformat(),
        },
        headers=csrf,
    )
    exp_code = exp_created.json()["data"]["short_code"]

    # Force expiration in DB to simulate time elapsing
    async with db_session_factory() as db:
        link = (
            await db.execute(select(ShortUrl).where(ShortUrl.short_code == exp_code))
        ).scalar_one()
        link.expires_at = utc_now() - timedelta(minutes=5)
        await db.commit()

    exp_resp = await client.get(f"/{exp_code}", follow_redirects=False)
    assert exp_resp.status_code == 410
    assert exp_resp.json()["data"]["reason"] == "expired"
