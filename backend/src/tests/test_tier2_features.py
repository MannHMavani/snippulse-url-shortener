"""Comprehensive automated tests for Tier 2 features:
1. Geo, OS & Device Smart Routing (priority rules, AND logic, fallback, analytics)
2. A/B Split Testing (weight validation, 7-day cookie stickiness, variant analytics)
3. Campaign Tags & Combined Campaign Analytics (multi-tag filtering, aggregation, deletion)
4. Bulk CSV Import (partial success, SSRF blocking) & Batch QR ZIP Export
"""

import io
import zipfile
from urllib.parse import unquote

import httpx
import pytest

from core.config import settings
from tests.conftest import fetch_csrf_header

_IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
_ANDROID_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)
_WINDOWS_DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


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
async def test_smart_routing_rules_and_fallback(client: httpx.AsyncClient) -> None:
    auth_headers = await _register_and_get_csrf(client, "smart@example.com")

    res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/global-fallback",
            "title": "Smart App Router",
            "routing_mode": "smart",
            "routing_rules": [
                {
                    "label": "India iOS",
                    "countries": ["IN"],
                    "os_list": ["iOS"],
                    "device_types": ["Mobile"],
                    "target_url": "https://apps.apple.com/in/app/snippulse",
                },
                {
                    "label": "Desktop Web",
                    "countries": [],
                    "os_list": [],
                    "device_types": ["Desktop"],
                    "target_url": "https://example.com/desktop-web",
                },
            ],
        },
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    data = res.json()["data"]
    code = data["short_code"]
    link_id = data["id"]
    assert data["routing_mode"] == "smart"
    assert len(data["routing_rules"]) == 2

    # 1. IN + iOS Mobile -> Rule 1
    r1 = await client.get(
        f"/{code}",
        headers={"X-Vercel-IP-Country": "IN", "User-Agent": _IPHONE_UA},
    )
    assert r1.status_code == 302
    assert r1.headers["location"] == "https://apps.apple.com/in/app/snippulse"

    # 2. US + Windows Desktop -> Rule 2
    r2 = await client.get(
        f"/{code}",
        headers={"X-Vercel-IP-Country": "US", "User-Agent": _WINDOWS_DESKTOP_UA},
    )
    assert r2.status_code == 302
    assert r2.headers["location"] == "https://example.com/desktop-web"

    # 3. US + Android Mobile -> Fallback
    r3 = await client.get(
        f"/{code}",
        headers={"X-Vercel-IP-Country": "US", "User-Agent": _ANDROID_UA},
    )
    assert r3.status_code == 302
    assert r3.headers["location"] == "https://example.com/global-fallback"

    # 4. Analytics shows route_breakdown for India iOS and Desktop Web
    ana_res = await client.get(f"/api/v1/links/{link_id}/analytics")
    assert ana_res.status_code == 200
    breakdown = {item["label"]: item for item in ana_res.json()["data"]["route_breakdown"]}
    assert breakdown["India iOS"]["clicks"] == 1
    assert breakdown["Desktop Web"]["clicks"] == 1


@pytest.mark.asyncio
async def test_ab_split_testing_stickiness_and_analytics(client: httpx.AsyncClient) -> None:
    auth_headers = await _register_and_get_csrf(client, "ab@example.com")

    # 1. Weights not summing to 100 rejected
    bad_res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/default",
            "routing_mode": "ab_test",
            "ab_variants": [
                {"label": "Control", "weight": 40, "target_url": "https://example.com/a"},
                {"label": "Challenger", "weight": 40, "target_url": "https://example.com/b"},
            ],
        },
        headers=auth_headers,
    )
    assert bad_res.status_code == 400
    assert bad_res.json()["error_code"] == "INVALID_AB_WEIGHTS"

    # 2. Valid 50/50 split test
    good_res = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/a",
            "routing_mode": "ab_test",
            "ab_variants": [
                {"label": "Variant A", "weight": 50, "target_url": "https://example.com/a"},
                {"label": "Variant B", "weight": 50, "target_url": "https://example.com/b"},
            ],
        },
        headers=auth_headers,
    )
    assert good_res.status_code == 201
    data = good_res.json()["data"]
    code = data["short_code"]
    link_id = data["id"]

    # 3. First visit sets sticky cookie ab_var_{link_id}
    first = await client.get(f"/{code}", headers={"User-Agent": _WINDOWS_DESKTOP_UA})
    assert first.status_code == 302
    first_target = first.headers["location"]
    assert first_target in {"https://example.com/a", "https://example.com/b"}
    sticky_cookie = unquote(client.cookies.get(f"ab_var_{link_id}") or "")
    assert sticky_cookie in {"Variant A", "Variant B"}

    # 4. Repeat visit with sticky cookie goes to the exact same destination
    second = await client.get(f"/{code}", headers={"User-Agent": _WINDOWS_DESKTOP_UA})
    assert second.status_code == 302
    assert second.headers["location"] == first_target

    # 5. Analytics reports 2 clicks and 1 unique visitor on that variant
    ana_res = await client.get(f"/api/v1/links/{link_id}/analytics")
    assert ana_res.status_code == 200
    rb = ana_res.json()["data"]["route_breakdown"]
    assert len(rb) == 1
    assert rb[0]["label"] == sticky_cookie
    assert rb[0]["clicks"] == 2
    assert rb[0]["unique_visitors"] == 1


@pytest.mark.asyncio
async def test_campaign_tags_filtering_and_analytics(client: httpx.AsyncClient) -> None:
    auth_headers = await _register_and_get_csrf(client, "campaigns@example.com")

    l1 = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/promo-1",
            "title": "Promo One",
            "tags": ["Launch 2026", "Email"],
        },
        headers=auth_headers,
    )
    assert l1.status_code == 201
    d1 = l1.json()["data"]
    assert [t["name"] for t in d1["tags"]] == ["launch-2026", "email"]

    l2 = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/promo-2",
            "title": "Promo Two",
            "tags": ["Launch 2026"],
        },
        headers=auth_headers,
    )
    assert l2.status_code == 201
    d2 = l2.json()["data"]

    # Tag filtering on GET /links
    list_launch = await client.get("/api/v1/links?tag=launch-2026")
    assert list_launch.status_code == 200
    assert list_launch.json()["data"]["total"] == 2

    list_email = await client.get("/api/v1/links?tag=email")
    assert list_email.status_code == 200
    assert list_email.json()["data"]["total"] == 1

    # Generate 1 QR click on link 1 and 1 direct click on link 2
    assert (await client.get(f"/{d1['short_code']}?s=qr")).status_code == 302
    assert (await client.get(f"/{d2['short_code']}")).status_code == 302

    # Campaigns summary
    camp_list = await client.get("/api/v1/analytics/campaigns")
    assert camp_list.status_code == 200
    by_name = {c["name"]: c for c in camp_list.json()["data"]}
    assert by_name["launch-2026"]["link_count"] == 2
    assert by_name["launch-2026"]["period_clicks"] == 2
    assert by_name["email"]["link_count"] == 1
    assert by_name["email"]["period_clicks"] == 1

    # Detailed campaign analytics
    detail = await client.get("/api/v1/analytics/campaigns/launch-2026")
    assert detail.status_code == 200
    detail_data = detail.json()["data"]
    assert detail_data["link_count"] == 2
    assert detail_data["period_clicks"] == 2
    assert len(detail_data["top_links"]) == 2
    src_map = {s["label"]: s["count"] for s in detail_data["sources"]}
    assert src_map.get("QR Scan") == 1
    assert src_map.get("Direct") == 1

    # Delete email tag
    email_tag_id = by_name["email"]["id"]
    del_res = await client.delete(f"/api/v1/links/tags/{email_tag_id}", headers=auth_headers)
    assert del_res.status_code == 200


@pytest.mark.asyncio
async def test_bulk_csv_import_and_qr_zip_export(client: httpx.AsyncClient) -> None:
    auth_headers = await _register_and_get_csrf(client, "bulkcsv@example.com")

    csv_content = (
        "original_url,custom_alias,title,tags,max_clicks\n"
        "https://example.com/bulk-1,bulk-one,Bulk One,spring;vip,100\n"
        "https://example.com/bulk-2,,Bulk Two,spring,\n"
        "http://127.0.0.1/ssrf-local,bad-local,Bad Local,,\n"
        "https://example.com/dup-alias,bulk-one,Duplicate Alias,,\n"
    )
    import_res = await client.post(
        "/api/v1/links/import",
        files={"file": ("links.csv", csv_content.encode("utf-8"), "text/csv")},
        headers=auth_headers,
    )
    assert import_res.status_code == 200, import_res.text
    report = import_res.json()["data"]
    assert report["created_count"] == 2
    assert report["failed_count"] == 2
    assert len(report["errors"]) == 2
    created_ids = [item["id"] for item in report["created_links"]]
    assert len(created_ids) == 2

    # Export Batch QR ZIP
    zip_res = await client.post(
        "/api/v1/links/qr-zip",
        json={
            "link_ids": created_ids,
            "format": "png",
            "size": 8,
            "preset_logo": "snippulse",
        },
        headers=auth_headers,
    )
    assert zip_res.status_code == 200
    assert zip_res.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
        names = zf.namelist()
        assert len(names) == 2
        assert all(name.endswith(".png") for name in names)
