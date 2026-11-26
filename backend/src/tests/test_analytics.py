"""Analytics overview, custom date ranges, unique visitor deduplication, and live SSE tests."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import update

from core.config import settings
from core.helpers.base import utc_now
from core.models import UrlClick
from tests.conftest import FakeRedis, fetch_csrf_header


@pytest.mark.asyncio
async def test_analytics_overview_and_per_link_breakdowns(client: httpx.AsyncClient) -> None:
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "stats@example.com", "password": "analytics-strong-password"},
        headers=csrf,
    )
    csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/product", "custom_alias": "stats-1"},
        headers=csrf,
    )
    link_id = created.json()["data"]["id"]

    # Two clicks from IP 203.0.113.10, one click from IP 203.0.113.20
    await client.get(
        "/stats-1",
        headers={
            "X-Forwarded-For": "203.0.113.10",
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari/604.1",
            "Referer": "https://github.com/org/repo?tab=readme",
        },
        follow_redirects=False,
    )
    await client.get(
        "/stats-1",
        headers={
            "X-Forwarded-For": "203.0.113.10",
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari/604.1",
            "Referer": "https://github.com/other",
        },
        follow_redirects=False,
    )
    await client.get(
        "/stats-1",
        headers={
            "X-Forwarded-For": "203.0.113.20",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Firefox/128.0",
        },
        follow_redirects=False,
    )

    overview = await client.get("/api/v1/analytics/overview?days=7")
    assert overview.status_code == 200
    ov_data = overview.json()["data"]
    assert ov_data["total_links"] == 1
    assert ov_data["active_links"] == 1
    assert ov_data["total_clicks"] == 3
    assert ov_data["unique_visitors"] == 2
    assert len(ov_data["daily_series"]) == 7

    detail = await client.get(f"/api/v1/links/{link_id}/analytics?days=7")
    assert detail.status_code == 200
    d_data = detail.json()["data"]
    assert d_data["period_clicks"] == 3
    assert d_data["unique_visitors"] == 2

    referrers = {item["label"]: item["count"] for item in d_data["top_referrers"]}
    assert referrers["github.com"] == 2
    assert referrers["Direct"] == 1

    devices = {item["label"]: item["count"] for item in d_data["devices"]}
    assert devices["Mobile"] == 2
    assert devices["Desktop"] == 1


@pytest.mark.asyncio
async def test_custom_date_range_filtering_and_validation(
    client: httpx.AsyncClient,
    db_session_factory,
) -> None:
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "range@example.com", "password": "range-strong-password-123"},
        headers=csrf,
    )
    csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}

    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/dated", "custom_alias": "dated-1"},
        headers=csrf,
    )
    link_id = created.json()["data"]["id"]

    # Generate 2 clicks today, then move one click back 12 days in DB
    await client.get(
        "/dated-1",
        headers={"X-Forwarded-For": "203.0.113.50", "X-Country-Code": "US"},
        follow_redirects=False,
    )
    await client.get(
        "/dated-1",
        headers={"X-Forwarded-For": "203.0.113.51", "X-Country-Code": "DE"},
        follow_redirects=False,
    )

    old_dt = datetime.now(UTC) - timedelta(days=12)
    async with db_session_factory() as db:
        from sqlalchemy import select

        first_click_id = (
            await db.execute(
                select(UrlClick.id)
                .where(UrlClick.short_url_id == link_id)
                .order_by(UrlClick.id.asc())
                .limit(1)
            )
        ).scalar_one()
        await db.execute(
            update(UrlClick).where(UrlClick.id == first_click_id).values(clicked_at=old_dt)
        )
        await db.commit()

    today_str = utc_now().date().isoformat()
    old_str = old_dt.date().isoformat()
    yesterday_str = (utc_now().date() - timedelta(days=1)).isoformat()

    # Query strictly for [old_str, old_str] -> only 1 click
    old_ov = await client.get(
        f"/api/v1/analytics/overview?start_date={old_str}&end_date={old_str}"
    )
    assert old_ov.status_code == 200
    old_ov_data = old_ov.json()["data"]
    assert old_ov_data["period_clicks"] == 1
    assert old_ov_data["total_clicks"] == 2
    assert old_ov_data["start_date"] == old_str
    assert old_ov_data["end_date"] == old_str
    assert len(old_ov_data["daily_series"]) == 1

    # Query link analytics for [yesterday, today] -> only the 2nd click (DE)
    recent_detail = await client.get(
        f"/api/v1/links/{link_id}/analytics?start_date={yesterday_str}&end_date={today_str}"
    )
    assert recent_detail.status_code == 200
    r_data = recent_detail.json()["data"]
    assert r_data["period_clicks"] == 1
    assert [c["label"] for c in r_data["countries"]] == ["DE"]

    # CSV export honors custom date range
    csv_resp = await client.get(
        f"/api/v1/links/{link_id}/analytics/export?start_date={yesterday_str}&end_date={today_str}"
    )
    assert csv_resp.status_code == 200
    assert f"{yesterday_str}_to_{today_str}.csv" in csv_resp.headers["content-disposition"]

    # Validation errors
    incomplete = await client.get(f"/api/v1/analytics/overview?start_date={today_str}")
    assert incomplete.status_code == 400

    inverted = await client.get(
        f"/api/v1/analytics/overview?start_date={today_str}&end_date={yesterday_str}"
    )
    assert inverted.status_code == 400

    too_wide_start = (utc_now().date() - timedelta(days=400)).isoformat()
    too_wide = await client.get(
        f"/api/v1/analytics/overview?start_date={too_wide_start}&end_date={today_str}"
    )
    assert too_wide.status_code == 400


@pytest.mark.asyncio
async def test_live_click_stream_snapshot_auth_idor_and_pubsub(
    client: httpx.AsyncClient,
    fake_redis: FakeRedis,
) -> None:
    # Unauthenticated request rejected
    unauth = await client.get("/api/v1/analytics/live?once=true")
    assert unauth.status_code == 401

    # User A registers & creates link
    csrf_a = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "livea@example.com", "password": "live-stream-pass-123"},
        headers=csrf_a,
    )
    csrf_a = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    created_a = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/live-a", "custom_alias": "live-a"},
        headers=csrf_a,
    )
    link_a_id = created_a.json()["data"]["id"]

    # Redirect on live-a publishes anonymized payload (no IP / ip_hash)
    await client.get(
        "/live-a",
        headers={
            "X-Forwarded-For": "203.0.113.77",
            "X-Country-Code": "JP",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) Chrome/126.0.0.0",
            "Referer": "https://news.ycombinator.com/item?id=1",
        },
        follow_redirects=False,
    )
    assert len(fake_redis.published) == 1
    _chan, raw_msg = fake_redis.published[0]
    published_event = json.loads(raw_msg)
    assert published_event["short_code"] == "live-a"
    assert published_event["country"] == "JP"
    assert published_event["referrer_domain"] == "news.ycombinator.com"
    assert "ip_hash" not in published_event
    assert "203.0.113.77" not in raw_msg

    # Snapshot SSE stream returns initial snapshot
    snap = await client.get(f"/api/v1/analytics/live?link_id={link_a_id}&once=true")
    assert snap.status_code == 200
    assert "text/event-stream" in snap.headers["content-type"]
    assert "event: snapshot" in snap.text
    assert '"JP":1' in snap.text or '"JP": 1' in snap.text

    # Live streaming receives newly published click via Pub/Sub
    async def _read_stream() -> str:
        resp = await client.get(f"/api/v1/analytics/live?link_id={link_a_id}&max_events=1")
        assert resp.status_code == 200
        return resp.text

    reader_task = asyncio.create_task(_read_stream())
    await asyncio.sleep(0.05)
    await client.get(
        "/live-a",
        headers={"X-Forwarded-For": "203.0.113.88", "X-Country-Code": "BR"},
        follow_redirects=False,
    )
    joined = await asyncio.wait_for(reader_task, timeout=2.0)
    assert "event: snapshot" in joined
    assert "event: click" in joined
    assert '"BR"' in joined

    # User B cannot subscribe to User A's link_id (IDOR -> 404)
    csrf_b = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "liveb@example.com", "password": "live-stream-pass-456"},
        headers=csrf_b,
    )
    idor = await client.get(f"/api/v1/analytics/live?link_id={link_a_id}&once=true")
    assert idor.status_code == 404


@pytest.mark.asyncio
async def test_live_geo_coordinates_and_city_sanitization(
    client: httpx.AsyncClient,
    fake_redis: FakeRedis,
) -> None:
    from core.helpers.geoip import resolve_geo_location

    # Unit checks for resolve_geo_location bounds and sanitization
    valid_geo = resolve_geo_location(
        "203.0.113.10",
        cf_country="jp",
        cf_city="Tokyo\x00\n",
        cf_lat="35.6762",
        cf_lon="139.6503",
    )
    assert valid_geo.country == "JP"
    assert valid_geo.city == "Tokyo"
    assert valid_geo.latitude == 35.6762
    assert valid_geo.longitude == 139.6503

    # Out-of-bounds or partial coordinates are nulled safely
    bad_geo = resolve_geo_location(
        "203.0.113.10",
        x_country="US",
        x_lat="999.0",
        x_lon="-74.0",
    )
    assert bad_geo.country == "US"
    assert bad_geo.latitude is None
    assert bad_geo.longitude is None

    # Integration check: redirect with X-Geo-* headers emits city/lat/lon in Pub/Sub payload
    csrf = await fetch_csrf_header(client)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "livegeo@example.com", "password": "live-geo-pass-123"},
        headers=csrf,
    )
    csrf = {"X-CSRF-Token": client.cookies.get(settings.csrf_cookie_name) or ""}
    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/geo", "custom_alias": "live-geo"},
        headers=csrf,
    )
    assert created.status_code == 201

    fake_redis.published.clear()
    await client.get(
        "/live-geo",
        headers={
            "X-Forwarded-For": "203.0.113.45",
            "X-Country-Code": "GB",
            "X-Geo-City": "London",
            "X-Geo-Lat": "51.5074",
            "X-Geo-Lon": "-0.1278",
        },
        follow_redirects=False,
    )
    assert len(fake_redis.published) == 1
    _chan, raw_msg = fake_redis.published[0]
    ev = json.loads(raw_msg)
    assert ev["country"] == "GB"
    assert ev["city"] == "London"
    assert ev["latitude"] == 51.5074
    assert ev["longitude"] == -0.1278

    # Vercel edge geo headers take precedence over downstream Cloudflare proxy US headers
    fake_redis.published.clear()
    await client.get(
        "/live-geo",
        headers={
            "X-Forwarded-For": "203.0.113.99",
            "X-Vercel-IP-Country": "IN",
            "X-Vercel-IP-City": "Mumbai",
            "X-Vercel-IP-Latitude": "19.0760",
            "X-Vercel-IP-Longitude": "72.8777",
            "CF-IPCountry": "US",
            "CF-IPCity": "Ashburn",
        },
        follow_redirects=False,
    )
    assert len(fake_redis.published) == 1
    _chan, raw_msg_in = fake_redis.published[0]
    ev_in = json.loads(raw_msg_in)
    assert ev_in["country"] == "IN"
    assert ev_in["city"] == "Mumbai"
    assert ev_in["latitude"] == 19.076
    assert ev_in["longitude"] == 72.8777

    # domain_id=0 filters cleanly to primary/default domain
    snap_default = await client.get("/api/v1/analytics/live?domain_id=0&once=true")
    assert snap_default.status_code == 200
    assert '"live-geo"' in snap_default.text
