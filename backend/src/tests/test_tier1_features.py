"""Comprehensive automated tests for Tier 1 features:
1. Password-Protected Links (Argon2id, cookie auth, rate limits, version invalidation)
2. QR Scan Attribution & Center Logo Overlays (ECC H upgrade, source tracking)
3. Crawler-Safe One-Time/Burn Links & OG Social Previews (Bot immunity, burn gate)
"""

import io

import httpx
import pytest
from PIL import Image

from core.config import settings
from tests.conftest import fetch_csrf_header


def _create_sample_png(size: int = 64) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGBA", (size, size), color=(255, 0, 0, 255))
    img.save(buf, format="PNG")
    return buf.getvalue()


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
async def test_password_protected_link_lifecycle(client: httpx.AsyncClient) -> None:
    csrf = await fetch_csrf_header(client)

    # 1. Anonymous user cannot create password-protected link
    res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/protected-secret",
            "password": "secretpassword123",
        },
        headers=csrf,
    )
    assert res.status_code == 403
    assert res.json()["error_code"] == "PASSWORD_AUTH_REQUIRED"

    # 2. Register user & create password-protected link
    auth_headers = await _register_and_get_csrf(client, "alice@example.com")
    res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/protected-secret",
            "title": "Confidential Document",
            "password": "secretpassword123",
        },
        headers=auth_headers,
    )
    assert res.status_code == 201
    data = res.json()["data"]
    short_code = data["short_code"]
    link_id = data["id"]
    assert data["has_password"] is True

    # 3. Public gate info returns gate_type="password" without revealing original_url
    gate_res = await client.get(f"/api/v1/links/{short_code}/gate-info")
    assert gate_res.status_code == 200
    gate_data = gate_res.json()["data"]
    assert gate_data["gate_type"] == "password"
    assert gate_data["title"] == "Confidential Document"
    assert "original_url" not in gate_data

    # 4. Direct GET /{short_code} without cookie returns 423 Locked
    red_res = await client.get(f"/{short_code}")
    assert red_res.status_code == 423
    assert red_res.json()["data"]["reason"] == "password_required"

    # 5. Invalid unlock password returns 400
    bad_unlock = await client.post(
        f"/api/v1/links/{short_code}/unlock",
        json={"password": "wrongpassword"},
    )
    assert bad_unlock.status_code == 400
    assert bad_unlock.json()["error_code"] == "INVALID_PASSWORD"

    # 6. Valid unlock password sets cookie and returns redirect destination
    good_unlock = await client.post(
        f"/api/v1/links/{short_code}/unlock",
        json={"password": "secretpassword123"},
    )
    assert good_unlock.status_code == 200
    assert good_unlock.json()["data"]["redirect_url"] == "https://example.com/protected-secret"
    cookie_name = f"link_unlock_{link_id}"
    assert cookie_name in good_unlock.cookies

    # 7. Subsequent visit with unlock cookie returns 302 directly
    client.cookies.set(cookie_name, good_unlock.cookies[cookie_name])
    unlocked_visit = await client.get(f"/{short_code}", follow_redirects=False)
    assert unlocked_visit.status_code == 302
    assert unlocked_visit.headers["location"] == "https://example.com/protected-secret"

    # 8. Updating the password bumps password_version and invalidates existing cookie
    patch_res = await client.patch(
        f"/api/v1/links/{link_id}",
        json={"password": "newpassword456"},
        headers=auth_headers,
    )
    assert patch_res.status_code == 200

    revoked_visit = await client.get(f"/{short_code}")
    assert revoked_visit.status_code == 423
    assert revoked_visit.json()["data"]["reason"] == "password_required"


@pytest.mark.asyncio
async def test_one_time_burn_link_lifecycle(client: httpx.AsyncClient) -> None:
    csrf = await fetch_csrf_header(client)

    # 1. Anonymous creation forbidden
    anon_res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/burn-notice",
            "is_one_time": True,
        },
        headers=csrf,
    )
    assert anon_res.status_code == 403
    assert anon_res.json()["error_code"] == "ONE_TIME_AUTH_REQUIRED"

    # 2. Authenticated creation auto-sets max_clicks = 1
    auth_headers = await _register_and_get_csrf(client, "bob@example.com")
    create_res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/burn-notice",
            "title": "One-Time Secret",
            "is_one_time": True,
        },
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    data = create_res.json()["data"]
    short_code = data["short_code"]
    assert data["is_one_time"] is True
    assert data["max_clicks"] == 1

    # 3. Gate info returns gate_type="burn"
    gate_res = await client.get(f"/api/v1/links/{short_code}/gate-info")
    assert gate_res.status_code == 200
    assert gate_res.json()["data"]["gate_type"] == "burn"

    # 4. Direct GET returns 423 burn_confirmation
    get_res = await client.get(f"/{short_code}")
    assert get_res.status_code == 423
    assert get_res.json()["data"]["reason"] == "burn_confirmation"

    # 5. Consume one-time link consumes the click and returns destination
    consume_res = await client.post(
        f"/api/v1/links/{short_code}/consume",
        json={"source": "direct"},
    )
    assert consume_res.status_code == 200
    assert consume_res.json()["data"]["redirect_url"] == "https://example.com/burn-notice"

    # 6. Subsequent visits return 410 LIMIT_REACHED
    dead_res = await client.get(f"/{short_code}")
    assert dead_res.status_code == 410
    assert dead_res.json()["data"]["reason"] == "limit_reached"


@pytest.mark.asyncio
async def test_social_bot_open_graph_protection(client: httpx.AsyncClient) -> None:
    auth_headers = await _register_and_get_csrf(client, "carol@example.com")

    # Create a link with custom OG tags and max_clicks=1
    create_res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/product/launch",
            "og_title": "Custom Summer Sale 2026",
            "og_description": "Exclusive discount codes for members.",
            "max_clicks": 1,
        },
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    data = create_res.json()["data"]
    short_code = data["short_code"]
    link_id = data["id"]

    # 1. WhatsApp Bot request receives 200 text/html with OG tags and DOES NOT consume click
    bot_res = await client.get(
        f"/{short_code}",
        headers={"User-Agent": "WhatsApp/2.23.23.82 A"},
    )
    assert bot_res.status_code == 200
    assert "text/html" in bot_res.headers["content-type"]
    html_body = bot_res.text
    assert '<meta property="og:title" content="Custom Summer Sale 2026"' in html_body
    expected_desc = 'content="Exclusive discount codes for members."'
    assert expected_desc in html_body

    # Confirm link still has 0 clicks
    link_res = await client.get(f"/api/v1/links/{link_id}", headers=auth_headers)
    assert link_res.json()["data"]["click_count"] == 0

    # 2. Human visitor visits and consumes the single click
    human_res = await client.get(
        f"/{short_code}",
        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
        follow_redirects=False,
    )
    assert human_res.status_code == 302
    assert human_res.headers["location"] == "https://example.com/product/launch"

    # Subsequent human visit is now expired
    expired_res = await client.get(f"/{short_code}")
    assert expired_res.status_code == 410


@pytest.mark.asyncio
async def test_qr_scan_attribution_and_logo_generation(client: httpx.AsyncClient) -> None:
    auth_headers = await _register_and_get_csrf(client, "dave@example.com")

    # 1. Create a short link
    create_res = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/qr-campaign"},
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    data = create_res.json()["data"]
    short_code = data["short_code"]
    link_id = data["id"]

    # 2. Generate QR code with preset logo
    qr_preset_res = await client.get(f"/api/v1/links/qr/{short_code}?preset_logo=snippulse")
    assert qr_preset_res.status_code == 200
    assert qr_preset_res.headers["content-type"] == "image/png"
    assert len(qr_preset_res.content) > 100

    # 3. Generate QR code with custom logo upload via POST multipart
    png_bytes = _create_sample_png(48)
    files = {"logo_file": ("logo.png", png_bytes, "image/png")}
    data_fields = {"format": "png", "preset_logo": "none"}
    qr_upload_res = await client.post(
        f"/api/v1/links/{link_id}/qr",
        data=data_fields,
        files=files,
        headers=auth_headers,
    )
    assert qr_upload_res.status_code == 200
    assert qr_upload_res.headers["content-type"] == "image/png"

    # 4. Visit link with ?s=qr
    qr_visit = await client.get(f"/{short_code}?s=qr", follow_redirects=False)
    assert qr_visit.status_code == 302

    # 5. Visit link without ?s=qr (direct)
    direct_visit = await client.get(f"/{short_code}", follow_redirects=False)
    assert direct_visit.status_code == 302

    # 6. Check link analytics sources breakdown
    analytics_res = await client.get(f"/api/v1/links/{link_id}/analytics", headers=auth_headers)
    assert analytics_res.status_code == 200
    sources = analytics_res.json()["data"]["sources"]
    source_labels = {item["label"]: item["count"] for item in sources}
    assert source_labels.get("QR Scan", 0) >= 1
    assert source_labels.get("Direct", 0) >= 1

    # 7. Check CSV export includes qr_clicks and direct_clicks headers
    csv_url = f"/api/v1/links/{link_id}/analytics/export"
    csv_res = await client.get(csv_url, headers=auth_headers)
    assert csv_res.status_code == 200
    csv_text = csv_res.text
    assert "qr_clicks" in csv_text
    assert "direct_clicks" in csv_text
