"""Tests for admin authentication, abuse queue triage, blocklist, and URL safety scan."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.models import AbuseReport, BlockedDomain, ShortUrl, User
from tests.conftest import fetch_csrf_header


@pytest.mark.asyncio
async def test_admin_auth_and_rbac_isolation(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Ensure non-admin, anonymous, and API-key callers are rejected from admin endpoints."""
    # 1. Anonymous request rejected with 401
    anon_resp = await client.get("/api/v1/admin/overview")
    assert anon_resp.status_code == 401
    assert anon_resp.json()["message"]

    csrf_headers = await fetch_csrf_header(client)

    # 2. Regular user registers and logs in
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "regular@example.com", "password": "SecurePassword123!"},
        headers=csrf_headers,
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["data"]["is_admin"] is False
    csrf_headers = await fetch_csrf_header(client)

    # Regular user attempting admin route rejected with 403 ADMIN_REQUIRED
    forbidden_resp = await client.get("/api/v1/admin/overview")
    assert forbidden_resp.status_code == 403
    assert forbidden_resp.json()["error_code"] == "ADMIN_REQUIRED"

    # 3. Create scoped API key as regular user
    key_resp = await client.post(
        "/api/v1/auth/api-keys",
        json={"name": "Test Key", "scopes": ["links:read", "links:write", "analytics:read"]},
        headers=csrf_headers,
    )
    assert key_resp.status_code == 201
    raw_key = key_resp.json()["data"]["raw_key"]

    # Request with API key but no session cookie must be rejected (401)
    client.cookies.clear()
    api_key_resp = await client.get(
        "/api/v1/admin/overview",
        headers={"X-API-Key": raw_key},
    )
    assert api_key_resp.status_code == 401

    # Log user back in to acquire session cookie
    csrf_fresh = await fetch_csrf_header(client)
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "regular@example.com", "password": "SecurePassword123!"},
        headers=csrf_fresh,
    )
    assert login_resp.status_code == 200

    # 4. Promote user to administrator in DB
    async with db_session_factory() as session:
        stmt = select(User).where(User.email == "regular@example.com")
        user = (await session.execute(stmt)).scalar_one()
        user.is_admin = True
        await session.commit()

    # Admin user now successfully retrieves overview
    overview_resp = await client.get("/api/v1/admin/overview")
    assert overview_resp.status_code == 200
    overview_data = overview_resp.json()["data"]
    assert "open_reports" in overview_data
    assert "blocked_domains_count" in overview_data

    # Profile endpoint reflects is_admin=True
    me_resp = await client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["is_admin"] is True

    # State mutations require CSRF header
    no_csrf_resp = await client.post(
        "/api/v1/admin/blocked-domains",
        json={"domain": "example-malicious.org"},
    )
    assert no_csrf_resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_abuse_reports_and_moderation(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Verify abuse reports listing, sibling resolution, link pausing, and domain blocking."""
    csrf_headers = await fetch_csrf_header(client)

    # 1. Register and promote admin user
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "admin@example.com", "password": "AdminPassword123!"},
        headers=csrf_headers,
    )
    assert reg_resp.status_code == 201
    csrf_headers = await fetch_csrf_header(client)

    async with db_session_factory() as session:
        stmt = select(User).where(User.email == "admin@example.com")
        u = (await session.execute(stmt)).scalar_one()
        u.is_admin = True
        await session.commit()

    # 2. Create short link
    link_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/target-page"},
        headers=csrf_headers,
    )
    assert link_resp.status_code == 201
    short_code = link_resp.json()["data"]["short_code"]

    # 3. Submit two abuse reports for this short code
    rep1_resp = await client.post(
        "/api/v1/links/report",
        json={
            "short_code": short_code,
            "reason": "phishing",
            "details": "Fake login form detected",
        },
        headers={"X-Forwarded-For": "198.51.100.1", **csrf_headers},
    )
    assert rep1_resp.status_code == 201

    rep2_resp = await client.post(
        "/api/v1/links/report",
        json={
            "short_code": short_code,
            "reason": "malware",
            "details": "Automatic download triggered",
        },
        headers={"X-Forwarded-For": "198.51.100.2", **csrf_headers},
    )
    assert rep2_resp.status_code == 201

    # 4. Admin lists reports and verifies sibling counts
    reports_resp = await client.get("/api/v1/admin/reports?status=open")
    assert reports_resp.status_code == 200
    items = reports_resp.json()["data"]["items"]
    assert len(items) == 2
    # Verify open_sibling_count is populated
    assert items[0]["open_sibling_count"] == 2
    assert items[0]["link_original_url"] == "https://example.com/target-page"
    report1_id = items[0]["id"]
    report2_id = items[1]["id"]

    # Search filter works
    search_resp = await client.get(f"/api/v1/admin/reports?search={short_code}")
    assert search_resp.status_code == 200
    assert len(search_resp.json()["data"]["items"]) == 2

    # 5. Admin moderates report1 with pause_and_resolve
    mod_resp = await client.post(
        f"/api/v1/admin/reports/{report1_id}/moderate",
        json={"action": "pause_and_resolve", "resolution_note": "Confirmed phishing page."},
        headers=csrf_headers,
    )
    assert mod_resp.status_code == 200
    mod_data = mod_resp.json()["data"]
    assert mod_data["action_taken"] == "pause_and_resolve"
    assert mod_data["resolved_sibling_count"] == 2
    assert mod_data["link_status"] == "paused"

    # Verify both reports in DB are now resolved with audit fields
    async with db_session_factory() as session:
        r1_stmt = select(AbuseReport).where(AbuseReport.id == report1_id)
        r2_stmt = select(AbuseReport).where(AbuseReport.id == report2_id)
        r1 = (await session.execute(r1_stmt)).scalar_one()
        r2 = (await session.execute(r2_stmt)).scalar_one()
        assert r1.status == "resolved"
        assert r2.status == "resolved"
        assert r1.resolution_note == "Confirmed phishing page."
        assert r1.reviewed_at is not None

        # Verify link is paused in DB
        l_stmt = select(ShortUrl).where(ShortUrl.short_code == short_code)
        link = (await session.execute(l_stmt)).scalar_one()
        assert link.is_active is False

    # Redirect to this paused link returns 410
    redirect_resp = await client.get(f"/{short_code}")
    assert redirect_resp.status_code == 410

    # 6. Test dismiss action on a new report
    link2_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/innocent-page"},
        headers=csrf_headers,
    )
    short_code2 = link2_resp.json()["data"]["short_code"]
    rep3_resp = await client.post(
        "/api/v1/links/report",
        json={"short_code": short_code2, "reason": "spam", "details": "Not spam actually"},
        headers=csrf_headers,
    )
    assert rep3_resp.status_code == 201
    async with db_session_factory() as session:
        r3_q = select(AbuseReport.id).where(AbuseReport.short_code == short_code2)
        report3_id = (await session.execute(r3_q)).scalar_one()

    dismiss_resp = await client.post(
        f"/api/v1/admin/reports/{report3_id}/moderate",
        json={"action": "dismiss", "resolution_note": "False positive report."},
        headers=csrf_headers,
    )
    assert dismiss_resp.status_code == 200

    async with db_session_factory() as session:
        r3_stmt = select(AbuseReport).where(AbuseReport.id == report3_id)
        l2_stmt = select(ShortUrl).where(ShortUrl.short_code == short_code2)
        r3 = (await session.execute(r3_stmt)).scalar_one()
        assert r3.status == "dismissed"
        link2 = (await session.execute(l2_stmt)).scalar_one()
        assert link2.is_active is True

    # 7. Test delete_and_block on a third report
    link3_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://malicious-zone.com/steal-creds"},
        headers=csrf_headers,
    )
    short_code3 = link3_resp.json()["data"]["short_code"]
    rep4_resp = await client.post(
        "/api/v1/links/report",
        json={"short_code": short_code3, "reason": "phishing", "details": "Direct phishing form"},
        headers=csrf_headers,
    )
    assert rep4_resp.status_code == 201
    async with db_session_factory() as session:
        r4_q = select(AbuseReport.id).where(AbuseReport.short_code == short_code3)
        report4_id = (await session.execute(r4_q)).scalar_one()

    del_block_resp = await client.post(
        f"/api/v1/admin/reports/{report4_id}/moderate",
        json={
            "action": "delete_and_block",
            "resolution_note": "Hostile domain blocked permanently.",
        },
        headers=csrf_headers,
    )
    assert del_block_resp.status_code == 200

    async with db_session_factory() as session:
        l3_stmt = select(ShortUrl).where(ShortUrl.short_code == short_code3)
        bd_stmt = select(BlockedDomain).where(BlockedDomain.domain == "malicious-zone.com")
        link3 = (await session.execute(l3_stmt)).scalar_one()
        assert link3.deleted is True
        # Verify malicious-zone.com was added to BlockedDomain
        bd = (await session.execute(bd_stmt)).scalar_one_or_none()
        assert bd is not None


@pytest.mark.asyncio
async def test_admin_blocked_domains_crud_and_retroactive_enforcement(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Test blocklist management and retroactive pausing of existing links."""
    csrf_headers = await fetch_csrf_header(client)

    # 1. Register and promote admin user
    await client.post(
        "/api/v1/auth/register",
        json={"email": "blockadmin@example.com", "password": "AdminPassword123!"},
        headers=csrf_headers,
    )
    csrf_headers = await fetch_csrf_header(client)
    async with db_session_factory() as session:
        u_stmt = select(User).where(User.email == "blockadmin@example.com")
        u = (await session.execute(u_stmt)).scalar_one()
        u.is_admin = True
        await session.commit()

    # 2. Create active links pointing to the target domain and a subdomain
    l1_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://toxic-domain.xyz/login"},
        headers=csrf_headers,
    )
    assert l1_resp.status_code == 201
    code1 = l1_resp.json()["data"]["short_code"]

    l2_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://auth.toxic-domain.xyz/portal"},
        headers=csrf_headers,
    )
    assert l2_resp.status_code == 201
    code2 = l2_resp.json()["data"]["short_code"]

    # 3. Add domain to blocklist with retroactive enforcement
    add_resp = await client.post(
        "/api/v1/admin/blocked-domains",
        json={
            "domain": "toxic-domain.xyz",
            "reason": "Known scam network",
            "pause_existing_links": True,
        },
        headers=csrf_headers,
    )
    assert add_resp.status_code == 200
    add_data = add_resp.json()["data"]
    assert add_data["domain"]["domain"] == "toxic-domain.xyz"
    assert add_data["paused_links_count"] == 2
    domain_id = add_data["domain"]["id"]

    # Verify both links in DB are now inactive
    async with db_session_factory() as session:
        l1_stmt = select(ShortUrl).where(ShortUrl.short_code == code1)
        l2_stmt = select(ShortUrl).where(ShortUrl.short_code == code2)
        link1 = (await session.execute(l1_stmt)).scalar_one()
        link2 = (await session.execute(l2_stmt)).scalar_one()
        assert link1.is_active is False
        assert link2.is_active is False

    # 4. Adding duplicate domain returns 400
    dup_resp = await client.post(
        "/api/v1/admin/blocked-domains",
        json={"domain": "toxic-domain.xyz"},
        headers=csrf_headers,
    )
    assert dup_resp.status_code == 400
    assert dup_resp.json()["error_code"] == "DOMAIN_ALREADY_BLOCKED"

    # 5. Invalid domains rejected
    bad_domain_resp = await client.post(
        "/api/v1/admin/blocked-domains",
        json={"domain": "localhost"},
        headers=csrf_headers,
    )
    assert bad_domain_resp.status_code == 400

    # 6. Attempting to create a new link to the blocked domain is rejected
    new_link_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://toxic-domain.xyz/new-victim"},
        headers=csrf_headers,
    )
    assert new_link_resp.status_code == 400
    assert new_link_resp.json()["error_code"] == "BLOCKED_DOMAIN"

    # Subdomain also rejected
    sub_link_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://secure.toxic-domain.xyz/login"},
        headers=csrf_headers,
    )
    assert sub_link_resp.status_code == 400
    assert sub_link_resp.json()["error_code"] == "BLOCKED_DOMAIN"

    # 7. List blocked domains
    list_resp = await client.get("/api/v1/admin/blocked-domains?search=toxic")
    assert list_resp.status_code == 200
    assert list_resp.json()["data"]["total"] >= 1

    # 8. Remove domain from blocklist
    del_resp = await client.delete(
        f"/api/v1/admin/blocked-domains/{domain_id}",
        headers=csrf_headers,
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["data"]["unblocked"] is True

    # Subsequent delete returns 404
    del_again_resp = await client.delete(
        f"/api/v1/admin/blocked-domains/{domain_id}",
        headers=csrf_headers,
    )
    assert del_again_resp.status_code == 404


@pytest.mark.asyncio
async def test_admin_url_safety_scanner(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Verify on-demand threat scanning with static rules, blocklist, and Safe Browsing."""
    csrf_headers = await fetch_csrf_header(client)

    # 1. Register and promote admin user
    await client.post(
        "/api/v1/auth/register",
        json={"email": "scanneradmin@example.com", "password": "AdminPassword123!"},
        headers=csrf_headers,
    )
    csrf_headers = await fetch_csrf_header(client)
    async with db_session_factory() as session:
        u_stmt = select(User).where(User.email == "scanneradmin@example.com")
        u = (await session.execute(u_stmt)).scalar_one()
        u.is_admin = True
        await session.commit()

    # 2. Scan known static malicious domain
    scan1_resp = await client.post(
        "/api/v1/admin/safety-scan",
        json={"url": "https://malware.testing.google.test/sample"},
        headers=csrf_headers,
    )
    assert scan1_resp.status_code == 200
    s1 = scan1_resp.json()["data"]
    assert s1["safe"] is False
    assert s1["blocked_by"] == "static"
    assert "MALWARE" in s1["threat_types"]

    # 3. Scan clean domain
    scan2_resp = await client.post(
        "/api/v1/admin/safety-scan",
        json={"url": "https://example.com/clean"},
        headers=csrf_headers,
    )
    assert scan2_resp.status_code == 200
    s2 = scan2_resp.json()["data"]
    assert s2["safe"] is True

    # 4. Scan URL pointing to report ID
    # Create link and report
    l_resp = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.org/suspicious-target"},
        headers=csrf_headers,
    )
    code = l_resp.json()["data"]["short_code"]
    rep_resp = await client.post(
        "/api/v1/links/report",
        json={"short_code": code, "reason": "phishing"},
        headers=csrf_headers,
    )
    assert rep_resp.status_code == 201
    async with db_session_factory() as session:
        rep_q = select(AbuseReport.id).where(AbuseReport.short_code == code)
        report_id = (await session.execute(rep_q)).scalar_one()

    scan3_resp = await client.post(
        "/api/v1/admin/safety-scan",
        json={"report_id": report_id},
        headers=csrf_headers,
    )
    assert scan3_resp.status_code == 200
    s3 = scan3_resp.json()["data"]
    assert s3["target_url"] == "https://example.org/suspicious-target"
    assert s3["safe"] is True
