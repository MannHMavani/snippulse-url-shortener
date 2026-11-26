"""Tests for Milestone 2 security, scalability, and product enhancements."""

import hashlib
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.analytics.stream_buffer import CLICKS_STREAM_KEY, enqueue_click_event, flush_click_batch
from core.config import settings
from core.helpers.base import extract_client_ip, utc_now
from core.helpers.mailer import pop_dev_outbox
from core.helpers.security import check_pwned_password
from core.models import AbuseReport, BlockedDomain, ShortUrl, UrlClick
from tests.conftest import FakeRedis, fetch_csrf_header


def test_trusted_proxy_ip_extraction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", ["127.0.0.1/32"])
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", True)

    trusted_req = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"X-Forwarded-For": "203.0.113.50, 127.0.0.1"},
    )
    assert extract_client_ip(trusted_req) == "203.0.113.50"

    untrusted_req = SimpleNamespace(
        client=SimpleNamespace(host="198.51.100.7"),
        headers={"X-Forwarded-For": "1.2.3.4"},
    )
    assert extract_client_ip(untrusted_req) == "198.51.100.7"


@pytest.mark.asyncio
async def test_hibp_k_anonymity_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ENABLE_HIBP_CHECK", True)
    breached_pw = "breached-test-password-12345"
    sha1 = hashlib.sha1(breached_pw.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
    suffix = sha1[5:]

    class _MockResp:
        status_code = 200
        text = f"{suffix}:42\n00000000000000000000000000000000000:1\n"

    class _MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def get(self, *_args, **_kwargs):
            return _MockResp()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **_kw: _MockClient())
    assert await check_pwned_password(breached_pw) is True
    assert await check_pwned_password("totally-unique-non-breached-passphrase-999!") is False


@pytest.mark.asyncio
async def test_change_forgot_and_reset_password_lifecycle(client: httpx.AsyncClient) -> None:
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "reset@example.com", "password": "initial-passphrase-2026"},
        headers=csrf,
    )

    fresh_csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    chg = await client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "initial-passphrase-2026",
            "new_password": "updated-passphrase-2026",
        },
        headers=fresh_csrf,
    )
    assert chg.status_code == 200

    # Forgot password always returns generic 200 and places single-use token in dev outbox
    pop_dev_outbox()
    forgot = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "reset@example.com"},
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert forgot.status_code == 200
    outbox = pop_dev_outbox()
    assert len(outbox) == 1
    reset_token = outbox[0]["reset_token"]

    # Complete reset
    reset_res = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "final-reset-passphrase-2026"},
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert reset_res.status_code == 200

    # Token cannot be reused
    reuse_res = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "another-passphrase-2026"},
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert reuse_res.status_code == 400

    # Login succeeds with final password
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset@example.com", "password": "final-reset-passphrase-2026"},
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert login_res.status_code == 200


@pytest.mark.asyncio
async def test_scoped_api_keys_and_revocation(client: httpx.AsyncClient) -> None:
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "apikey@example.com", "password": "api-key-passphrase-2026"},
        headers=csrf,
    )
    user_csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    # Create read-only API key
    ro_resp = await client.post(
        "/api/v1/auth/api-keys",
        json={"name": "CI Reader", "scopes": ["links:read"], "expires_in_days": 30},
        headers=user_csrf,
    )
    assert ro_resp.status_code == 201
    ro_key = ro_resp.json()["data"]["raw_key"]
    ro_id = ro_resp.json()["data"]["api_key"]["id"]

    # Create read/write API key
    rw_resp = await client.post(
        "/api/v1/auth/api-keys",
        json={"name": "Automation", "scopes": ["links:read", "links:write"]},
        headers=user_csrf,
    )
    rw_key = rw_resp.json()["data"]["raw_key"]

    # Clear browser session cookies to test pure API-key auth without CSRF
    client.cookies.clear()

    # Read-only key cannot create a link (403 insufficient scope)
    forbidden = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/blocked-write"},
        headers={"X-API-Key": ro_key},
    )
    assert forbidden.status_code == 403

    # Write key can create custom alias without CSRF header
    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/via-api-key", "custom_alias": "api-link-1"},
        headers={"Authorization": f"Bearer {rw_key}"},
    )
    assert created.status_code == 201

    # Read-only key can list links
    listed = await client.get("/api/v1/links", headers={"X-API-Key": ro_key})
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1

    # Re-authenticate as cookie user to revoke read-only key
    csrf2 = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/login",
        json={"email": "apikey@example.com", "password": "api-key-passphrase-2026"},
        headers=csrf2,
    )
    del_resp = await client.delete(
        f"/api/v1/auth/api-keys/{ro_id}",
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert del_resp.status_code == 200

    client.cookies.clear()
    revoked_try = await client.get("/api/v1/links", headers={"X-API-Key": ro_key})
    assert revoked_try.status_code == 401


@pytest.mark.asyncio
async def test_guest_claim_scheduled_blocklist_abuse_qr_and_csv_escaping(
    client: httpx.AsyncClient,
    fake_redis: FakeRedis,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Seed a blocked domain in DB
    async with db_session_factory() as db:
        db.add(BlockedDomain(domain="evil-phish.example", reason="Known phishing"))
        await db.commit()

    csrf = await fetch_csrf_header(client)

    # Blocked domain rejected
    blocked = await client.post(
        "/api/v1/links",
        json={"original_url": "https://login.evil-phish.example/steal"},
        headers=csrf,
    )
    assert blocked.status_code == 400

    # Negative 404 cache populated on missing slug
    miss = await client.get("/missing-slug-999", follow_redirects=False)
    assert miss.status_code == 404
    assert "link:404:missing-slug-999" in fake_redis.kv

    # Anonymous link returns single-use claim_token
    anon = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/guest-link"},
        headers=csrf,
    )
    assert anon.status_code == 201
    anon_data = anon.json()["data"]
    assert anon_data["claim_token"]

    # Register user and claim the guest link
    await client.post(
        "/api/v1/auth/register",
        json={"email": "claimer@example.com", "password": "claimer-passphrase-2026"},
        headers={"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    user_csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    claim_ok = await client.post(
        "/api/v1/links/claim",
        json={
            "claims": [
                {"short_code": anon_data["short_code"], "claim_token": anon_data["claim_token"]}
            ]
        },
        headers=user_csrf,
    )
    assert claim_ok.status_code == 200
    assert claim_ok.json()["data"]["claimed_count"] == 1

    # Second claim attempt fails (single-use hash cleared)
    claim_again = await client.post(
        "/api/v1/links/claim",
        json={
            "claims": [
                {"short_code": anon_data["short_code"], "claim_token": anon_data["claim_token"]}
            ]
        },
        headers=user_csrf,
    )
    assert claim_again.status_code == 400

    # Scheduled activates_at in future returns 410 scheduled, then 302 once active
    sched = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/future-launch",
            "custom_alias": "future-1",
            "title": "=HYPERLINK(\"http://evil\",\"click\")",
            "activates_at": (utc_now() + timedelta(hours=2)).isoformat(),
        },
        headers=user_csrf,
    )
    assert sched.status_code == 201
    sched_id = sched.json()["data"]["id"]

    r_sched = await client.get("/future-1", follow_redirects=False)
    assert r_sched.status_code == 410
    assert r_sched.json()["data"]["reason"] == "scheduled"

    # CSV export neutralizes formula injection
    csv_resp = await client.get("/api/v1/links/export")
    assert csv_resp.status_code == 200
    assert "'=HYPERLINK" in csv_resp.text

    # QR Studio customized SVG + invalid color rejection
    qr_svg = await client.get(
        f"/api/v1/links/{sched_id}/qr?format=svg&fg=%234F46E5&bg=%23F8FAFC&size=12&ecc=H"
    )
    assert qr_svg.status_code == 200
    assert "#4F46E5" in qr_svg.text
    assert "#F8FAFC" in qr_svg.text

    bad_qr = await client.get(f"/api/v1/links/{sched_id}/qr?format=svg&fg=red")
    assert bad_qr.status_code == 400

    # Public abuse report
    report = await client.post(
        "/api/v1/links/report",
        json={"short_code": "future-1", "reason": "phishing", "details": "Suspicious form"},
        headers=user_csrf,
    )
    assert report.status_code == 201
    async with db_session_factory() as db:
        reports = (await db.execute(select(AbuseReport))).scalars().all()
        assert len(reports) == 1
        assert reports[0].short_code == "future-1"


@pytest.mark.asyncio
async def test_redis_stream_batch_flushing_and_country_breakdown(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    class FakeStreamRedis:
        def __init__(self) -> None:
            self.streams: dict[str, list[tuple[str, dict[str, str]]]] = {}
            self.acked: list[str] = []

        async def xadd(self, name: str, fields: dict[str, str], **_kw) -> str:
            msg_id = f"{len(self.streams.get(name, [])) + 1}-0"
            self.streams.setdefault(name, []).append((msg_id, fields))
            return msg_id

        async def xgroup_create(self, *_args, **_kw) -> None:
            return None

        async def xreadgroup(self, _g, _c, streams: dict[str, str], count: int = 100):
            items = self.streams.get(CLICKS_STREAM_KEY, [])[:count]
            if not items:
                return []
            self.streams[CLICKS_STREAM_KEY] = self.streams[CLICKS_STREAM_KEY][count:]
            return [(CLICKS_STREAM_KEY, items)]

        async def xack(self, _name: str, _group: str, *ids: str) -> int:
            self.acked.extend(ids)
            return len(ids)

    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "stream@example.com", "password": "stream-test-passphrase-2026"},
        headers=csrf,
    )
    user_csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/stream", "custom_alias": "stream-1"},
        headers=user_csrf,
    )
    link_id = created.json()["data"]["id"]

    stream_redis = FakeStreamRedis()
    assert await enqueue_click_event(
        stream_redis,
        short_url_id=link_id,
        user_agent="Mozilla/5.0 Chrome/126.0",
        referer="https://duckduckgo.com/?q=test",
        client_ip="198.51.100.10",
        cf_country="IN",
        x_country=None,
        increment_counter=True,
    )
    flushed = await flush_click_batch(stream_redis, db_session_factory, batch_size=50)
    assert flushed == 1
    assert len(stream_redis.acked) == 1

    async with db_session_factory() as db:
        link = (await db.execute(select(ShortUrl).where(ShortUrl.id == link_id))).scalar_one()
        assert link.click_count == 1
        clicks_stmt = select(UrlClick).where(UrlClick.short_url_id == link_id)
        clicks = (await db.execute(clicks_stmt)).scalars().all()
        assert len(clicks) == 1
        assert clicks[0].country == "IN"

    analytics = await client.get(f"/api/v1/links/{link_id}/analytics?days=7")
    assert analytics.status_code == 200
    countries = {c["label"]: c["count"] for c in analytics.json()["data"]["countries"]}
    assert countries["IN"] == 1

    csv_export = await client.get(f"/api/v1/links/{link_id}/analytics/export?days=7")
    assert csv_export.status_code == 200
    assert "date,clicks,unique_visitors" in csv_export.text


@pytest.mark.asyncio
async def test_bulk_link_actions_pause_resume_delete_and_idor(
    client: httpx.AsyncClient,
) -> None:
    # Owner A creates 2 links
    csrf_a = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "bulk-a@example.com", "password": "bulk-passphrase-a-2026"},
        headers=csrf_a,
    )
    user_a_csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    a1_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/a1", "custom_alias": "bulk-a1"},
        headers=user_a_csrf,
    )
    a2_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/a2", "custom_alias": "bulk-a2"},
        headers=user_a_csrf,
    )
    a1_id = a1_resp.json()["data"]["id"]
    a2_id = a2_resp.json()["data"]["id"]

    # Owner B creates 1 link in an isolated session
    client.cookies.clear()
    csrf_b = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "bulk-b@example.com", "password": "bulk-passphrase-b-2026"},
        headers=csrf_b,
    )
    user_b_csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    b1_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/b1", "custom_alias": "bulk-b1"},
        headers=user_b_csrf,
    )
    b1_id = b1_resp.json()["data"]["id"]

    # Log back in as Owner A
    client.cookies.clear()
    csrf_a2 = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/login",
        json={"email": "bulk-a@example.com", "password": "bulk-passphrase-a-2026"},
        headers=csrf_a2,
    )
    a_headers = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    # Missing CSRF should be rejected
    no_csrf = await client.post(
        "/api/v1/links/bulk",
        json={"link_ids": [a1_id], "action": "pause"},
    )
    assert no_csrf.status_code == 403

    # Bulk pause including B's ID only affects A's 2 links (IDOR protected)
    paused = await client.post(
        "/api/v1/links/bulk",
        json={"link_ids": [a1_id, a2_id, b1_id], "action": "pause"},
        headers=a_headers,
    )
    assert paused.status_code == 200
    assert paused.json()["data"]["updated_count"] == 2
    assert (await client.get("/bulk-a1", follow_redirects=False)).status_code == 410
    assert (await client.get("/bulk-b1", follow_redirects=False)).status_code == 302

    # Bulk resume restores A's links
    resumed = await client.post(
        "/api/v1/links/bulk",
        json={"link_ids": [a1_id, a2_id], "action": "resume"},
        headers=a_headers,
    )
    assert resumed.status_code == 200
    assert resumed.json()["data"]["updated_count"] == 2
    assert (await client.get("/bulk-a1", follow_redirects=False)).status_code == 302

    # Bulk delete soft-deletes selected owned link
    deleted = await client.post(
        "/api/v1/links/bulk",
        json={"link_ids": [a1_id], "action": "delete"},
        headers=a_headers,
    )
    assert deleted.status_code == 200
    assert deleted.json()["data"]["updated_count"] == 1
    assert (await client.get(f"/api/v1/links/{a1_id}")).status_code == 404


def test_normalize_asyncpg_url_for_neon() -> None:
    from core.database import normalize_asyncpg_url

    neon_url = (
        "postgresql://neondb_owner:secret@ep-calm-123.us-east-2.aws.neon.tech/"
        "neondb?sslmode=require&channel_binding=require"
    )
    clean_url, connect_args = normalize_asyncpg_url(neon_url)
    assert clean_url == (
        "postgresql+asyncpg://neondb_owner:secret@ep-calm-123.us-east-2.aws.neon.tech/neondb"
    )
    assert connect_args == {"ssl": "require"}

    sqlite_url, sqlite_args = normalize_asyncpg_url("sqlite+aiosqlite:///:memory:")
    assert sqlite_url == "sqlite+aiosqlite:///:memory:"
    assert sqlite_args == {}
