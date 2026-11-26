"""Custom domain registration, verification, scoped namespaces, and branded redirect tests."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.domains import helpers as domain_helpers
from core.config import settings
from core.models import BlockedDomain, CustomDomain, ShortUrl
from tests.conftest import fetch_csrf_header


async def _register_and_get_csrf(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    csrf = await fetch_csrf_header(client)
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "secure-passphrase-123"},
        headers=csrf,
    )
    assert resp.status_code == 201
    return {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}


@pytest.mark.asyncio
async def test_domain_registration_and_validation(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    csrf = await _register_and_get_csrf(client, "domains_owner1@example.com")

    # 1. Reject invalid domains
    bad_domains = ["192.168.1.1", "localhost", "singlelabel", "-invalid.com", "snippulse.local"]
    for bad_domain in bad_domains:
        resp = await client.post(
            "/api/v1/domains",
            json={"domain": bad_domain},
            headers=csrf,
        )
        assert resp.status_code == 400, f"Expected 400 for {bad_domain}"

    # 2. Reject self-referential loop fallback URLs
    loop_resp = await client.post(
        "/api/v1/domains",
        json={
            "domain": "go.brandloop.com",
            "root_redirect_url": "https://go.brandloop.com/somewhere",
        },
        headers=csrf,
    )
    assert loop_resp.status_code == 400
    assert "itself" in loop_resp.json()["message"].lower()

    # 3. Reject blocked domain
    async with db_session_factory() as db:
        db.add(BlockedDomain(domain="malicious-hub.com", reason="phishing"))
        await db.commit()

    blocked_resp = await client.post(
        "/api/v1/domains",
        json={"domain": "go.malicious-hub.com"},
        headers=csrf,
    )
    assert blocked_resp.status_code == 400
    assert "blocked" in blocked_resp.json()["message"].lower()

    # 4. Valid registration succeeds
    valid_resp = await client.post(
        "/api/v1/domains",
        json={
            "domain": "go.mybrand.com",
            "root_redirect_url": "https://mybrand.com",
            "custom_404_url": "https://mybrand.com/lost",
        },
        headers=csrf,
    )
    assert valid_resp.status_code == 201
    data = valid_resp.json()["data"]
    assert data["domain"] == "go.mybrand.com"
    assert data["is_verified"] is False
    assert data["cname_target"] == settings.CUSTOM_DOMAIN_CNAME_TARGET
    assert data["txt_host"] == "_snippulse-verify.go.mybrand.com"
    assert data["txt_value"].startswith("sp-verify=")

    # 5. Duplicate domain registration for same user rejected
    dup_resp = await client.post(
        "/api/v1/domains",
        json={"domain": "go.mybrand.com"},
        headers=csrf,
    )
    assert dup_resp.status_code == 400


@pytest.mark.asyncio
async def test_domain_quota_limit(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csrf = await _register_and_get_csrf(client, "quota_user@example.com")
    monkeypatch.setattr(settings, "MAX_CUSTOM_DOMAINS_PER_USER", 2)

    resp1 = await client.post("/api/v1/domains", json={"domain": "one.domain.com"}, headers=csrf)
    assert resp1.status_code == 201

    resp2 = await client.post("/api/v1/domains", json={"domain": "two.domain.com"}, headers=csrf)
    assert resp2.status_code == 201

    resp3 = await client.post("/api/v1/domains", json={"domain": "three.domain.com"}, headers=csrf)
    assert resp3.status_code == 400
    assert "limit" in resp3.json()["message"].lower()


@pytest.mark.asyncio
async def test_domain_listing_and_filtering(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    csrf = await _register_and_get_csrf(client, "listing_user@example.com")

    # Add 2 domains
    d1 = await client.post("/api/v1/domains", json={"domain": "link1.company.org"}, headers=csrf)
    assert d1.status_code == 201
    d1_id = d1.json()["data"]["id"]

    d2 = await client.post("/api/v1/domains", json={"domain": "link2.company.org"}, headers=csrf)
    assert d2.status_code == 201

    # Manually mark d1 as verified in DB
    async with db_session_factory() as db:
        cd_stmt = select(CustomDomain).where(CustomDomain.id == d1_id)
        cd_row = (await db.execute(cd_stmt)).scalar_one()
        cd_row.is_verified = True
        await db.commit()

    # List all
    all_resp = await client.get("/api/v1/domains", headers=csrf)
    assert all_resp.status_code == 200
    assert len(all_resp.json()["data"]) == 2

    # List verified only
    ver_resp = await client.get("/api/v1/domains?verified_only=true", headers=csrf)
    assert ver_resp.status_code == 200
    ver_data = ver_resp.json()["data"]
    assert len(ver_data) == 1
    assert ver_data[0]["domain"] == "link1.company.org"


@pytest.mark.asyncio
async def test_dns_verification_flow(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csrf = await _register_and_get_csrf(client, "dns_test_user@example.com")

    reg = await client.post("/api/v1/domains", json={"domain": "verify.target.io"}, headers=csrf)
    assert reg.status_code == 201
    domain_id = reg.json()["data"]["id"]
    token = reg.json()["data"]["txt_value"]

    # 1. Failed verification: neither TXT nor CNAME
    async def mock_lookup_empty(_name: str, _qtype: str) -> list[str]:
        return []

    monkeypatch.setattr(domain_helpers, "default_doh_lookup", mock_lookup_empty)
    fail_both = await client.post(f"/api/v1/domains/{domain_id}/verify", headers=csrf)
    assert fail_both.status_code == 200
    assert fail_both.json()["data"]["verified"] is False
    assert fail_both.json()["data"]["txt_verified"] is False
    assert fail_both.json()["data"]["cname_verified"] is False

    # 2. Failed verification: TXT valid, CNAME missing
    async def mock_lookup_txt_only(name: str, qtype: str) -> list[str]:
        if qtype == "TXT" and "_snippulse-verify" in name:
            return [token]
        return []

    monkeypatch.setattr(domain_helpers, "default_doh_lookup", mock_lookup_txt_only)
    fail_cname = await client.post(f"/api/v1/domains/{domain_id}/verify", headers=csrf)
    assert fail_cname.status_code == 200
    assert fail_cname.json()["data"]["verified"] is False
    assert fail_cname.json()["data"]["txt_verified"] is True
    assert fail_cname.json()["data"]["cname_verified"] is False

    # 3. Successful verification: both TXT and CNAME valid
    async def mock_lookup_success(name: str, qtype: str) -> list[str]:
        if qtype == "TXT" and "_snippulse-verify" in name:
            return [f'"{token}"']
        if qtype == "CNAME":
            return [f"{settings.CUSTOM_DOMAIN_CNAME_TARGET}."]
        return []

    monkeypatch.setattr(domain_helpers, "default_doh_lookup", mock_lookup_success)
    success = await client.post(f"/api/v1/domains/{domain_id}/verify", headers=csrf)
    assert success.status_code == 200
    assert success.json()["data"]["verified"] is True
    assert success.json()["data"]["txt_verified"] is True
    assert success.json()["data"]["cname_verified"] is True


@pytest.mark.asyncio
async def test_domain_update_and_deletion_archival(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    csrf = await _register_and_get_csrf(client, "update_del_user@example.com")

    reg = await client.post("/api/v1/domains", json={"domain": "archival.brand.com"}, headers=csrf)
    domain_id = reg.json()["data"]["id"]

    # Mark verified
    async with db_session_factory() as db:
        cd_stmt = select(CustomDomain).where(CustomDomain.id == domain_id)
        cd_row = (await db.execute(cd_stmt)).scalar_one()
        cd_row.is_verified = True
        await db.commit()

    # Create link under this domain
    created_link = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://destination.com/page",
            "custom_alias": "brand-slug",
            "domain_id": domain_id,
        },
        headers=csrf,
    )
    assert created_link.status_code == 201
    link_data = created_link.json()["data"]
    assert link_data["domain_id"] == domain_id
    assert link_data["short_url"] == "https://archival.brand.com/brand-slug"

    # Update domain settings
    upd = await client.patch(
        f"/api/v1/domains/{domain_id}",
        json={"is_active": False, "root_redirect_url": "https://brand.com/root"},
        headers=csrf,
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["is_active"] is False
    assert upd.json()["data"]["root_redirect_url"] == "https://brand.com/root"

    # Delete domain
    del_resp = await client.delete(f"/api/v1/domains/{domain_id}", headers=csrf)
    assert del_resp.status_code == 200
    assert del_resp.json()["data"]["archived_links_count"] == 1

    # Verify link is archived (deleted = True, is_active = False, domain_id retained)
    async with db_session_factory() as db:
        link_row = (await db.execute(
            select(ShortUrl).where(ShortUrl.short_code == "brand-slug")
        )).scalar_one()
        assert link_row.deleted is True
        assert link_row.is_active is False
        assert link_row.domain_id == domain_id


@pytest.mark.asyncio
async def test_domain_scoped_namespace_and_branded_redirects(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # 1. Register User A with go.brand-alpha.com
    csrf_a = await _register_and_get_csrf(client, "owner_alpha@example.com")
    reg_a = await client.post(
        "/api/v1/domains",
        json={"domain": "go.brand-alpha.com"},
        headers=csrf_a,
    )
    domain_a_id = reg_a.json()["data"]["id"]

    async with db_session_factory() as db:
        cd_stmt_a = select(CustomDomain).where(CustomDomain.id == domain_a_id)
        cd_a = (await db.execute(cd_stmt_a)).scalar_one()
        cd_a.is_verified = True
        cd_a.custom_404_url = "https://brand-alpha.com/404"
        await db.commit()

    # 2. Register User B with go.brand-beta.com
    client.cookies.clear()
    csrf_b = await _register_and_get_csrf(client, "owner_beta@example.com")
    reg_b = await client.post(
        "/api/v1/domains",
        json={"domain": "go.brand-beta.com"},
        headers=csrf_b,
    )
    domain_b_id = reg_b.json()["data"]["id"]

    async with db_session_factory() as db:
        cd_stmt_b = select(CustomDomain).where(CustomDomain.id == domain_b_id)
        cd_b = (await db.execute(cd_stmt_b)).scalar_one()
        cd_b.is_verified = True
        await db.commit()

    # 3. Create /launch on brand Alpha
    client.cookies.clear()
    csrf_alpha = await fetch_csrf_header(client)
    login_a = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner_alpha@example.com", "password": "secure-passphrase-123"},
        headers=csrf_alpha,
    )
    assert login_a.status_code == 200
    csrf_a = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    resp_alpha = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://brand-alpha.com/campaign",
            "custom_alias": "launch",
            "domain_id": domain_a_id,
        },
        headers=csrf_a,
    )
    assert resp_alpha.status_code == 201

    # 4. Create /launch on brand Beta (Must succeed! Independent namespace)
    client.cookies.clear()
    csrf_beta = await fetch_csrf_header(client)
    login_b = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner_beta@example.com", "password": "secure-passphrase-123"},
        headers=csrf_beta,
    )
    assert login_b.status_code == 200
    csrf_b = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    resp_beta = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://brand-beta.com/different-launch",
            "custom_alias": "launch",
            "domain_id": domain_b_id,
        },
        headers=csrf_b,
    )
    assert resp_beta.status_code == 201

    # 5. Create /launch on default domain (Must also succeed!)
    resp_default = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://default-landing.com/promo",
            "custom_alias": "launch",
        },
        headers=csrf_b,
    )
    assert resp_default.status_code == 201

    # 6. Duplicate /launch on same brand Alpha returns 409 Conflict
    client.cookies.clear()
    csrf_alpha = await fetch_csrf_header(client)
    login_a = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner_alpha@example.com", "password": "secure-passphrase-123"},
        headers=csrf_alpha,
    )
    assert login_a.status_code == 200
    csrf_a = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    dup_alpha = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://another.com",
            "custom_alias": "launch",
            "domain_id": domain_a_id,
        },
        headers=csrf_a,
    )
    assert dup_alpha.status_code == 409

    # 7. Test branded redirect routing
    # Request on go.brand-alpha.com -> brand-alpha destination
    red_a = await client.get("/launch", headers={"Host": "go.brand-alpha.com"})
    assert red_a.status_code == 302
    assert red_a.headers["location"] == "https://brand-alpha.com/campaign"

    # Request on go.brand-beta.com -> brand-beta destination
    red_b = await client.get("/launch", headers={"Host": "go.brand-beta.com"})
    assert red_b.status_code == 302
    assert red_b.headers["location"] == "https://brand-beta.com/different-launch"

    # Request on default host (testserver) -> default destination
    red_def = await client.get("/launch", headers={"Host": "testserver"})
    assert red_def.status_code == 302
    assert red_def.headers["location"] == "https://default-landing.com/promo"

    # 8. Test custom 404 payload on missing slug
    missing = await client.get("/unknown-slug", headers={"Host": "go.brand-alpha.com"})
    assert missing.status_code == 404
    assert missing.json()["data"]["custom_404_url"] == "https://brand-alpha.com/404"


@pytest.mark.asyncio
async def test_edge_root_resolution(
    client: httpx.AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    fake_redis,
) -> None:
    csrf = await _register_and_get_csrf(client, "edge_resolver@example.com")
    reg = await client.post(
        "/api/v1/domains",
        json={
            "domain": "resolve.domain.org",
            "root_redirect_url": "https://domain.org/home",
            "custom_404_url": "https://domain.org/404",
        },
        headers=csrf,
    )
    dom_id = reg.json()["data"]["id"]

    # Before verification -> found=False
    unver = await client.get("/api/v1/domains/resolve-root?host=resolve.domain.org")
    assert unver.status_code == 200
    assert unver.json()["data"]["found"] is False

    # After verification -> found=True
    async with db_session_factory() as db:
        cd_stmt = select(CustomDomain).where(CustomDomain.id == dom_id)
        cd_row = (await db.execute(cd_stmt)).scalar_one()
        cd_row.is_verified = True
        await db.commit()
    await fake_redis.delete("domain:resolve.domain.org")

    ver = await client.get("/api/v1/domains/resolve-root?host=resolve.domain.org")
    assert ver.status_code == 200
    assert ver.json()["data"]["found"] is True
    assert ver.json()["data"]["root_redirect_url"] == "https://domain.org/home"
    assert ver.json()["data"]["custom_404_url"] == "https://domain.org/404"

    # Primary host check -> found=False
    prim = await client.get("/api/v1/domains/resolve-root?host=localhost")
    assert prim.status_code == 200
    assert prim.json()["data"]["found"] is False
