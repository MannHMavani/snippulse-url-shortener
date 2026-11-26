"""Link CRUD, custom alias validation, IDOR ownership, and QR code tests."""

import httpx
import pytest

from core.config import settings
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
async def test_anonymous_link_creation_and_public_qr(client: httpx.AsyncClient) -> None:
    csrf = await fetch_csrf_header(client)

    # Anonymous custom alias rejected
    denied = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/article", "custom_alias": "my-brand"},
        headers=csrf,
    )
    assert denied.status_code == 403

    # Anonymous standard creation succeeds
    created = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/article"},
        headers=csrf,
    )
    assert created.status_code == 201
    data = created.json()["data"]
    assert len(data["short_code"]) == 7
    assert data["is_custom_alias"] is False
    assert data["id"] is None

    # Public QR download (PNG and SVG)
    png_resp = await client.get(f"/api/v1/links/qr/{data['short_code']}?format=png")
    assert png_resp.status_code == 200
    assert png_resp.headers["content-type"] == "image/png"
    assert png_resp.content.startswith(b"\x89PNG")
    assert png_resp.headers["x-content-type-options"] == "nosniff"
    assert "attachment" in png_resp.headers["content-disposition"]

    svg_resp = await client.get(f"/api/v1/links/qr/{data['short_code']}?format=svg")
    assert svg_resp.status_code == 200
    assert svg_resp.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in svg_resp.content


@pytest.mark.asyncio
async def test_authenticated_alias_validation_and_idor_isolation(
    client: httpx.AsyncClient,
) -> None:
    csrf_a = await _register_and_get_csrf(client, "owner@example.com")

    # Reserved alias rejected
    reserved = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com", "custom_alias": "dashboard"},
        headers=csrf_a,
    )
    assert reserved.status_code == 400

    # Valid custom alias created
    created = await client.post(
        "/api/v1/links",
        json={
            "original_url": "https://example.com/launch",
            "custom_alias": "Launch-2026",
            "title": "Product Launch",
        },
        headers=csrf_a,
    )
    assert created.status_code == 201
    link_data = created.json()["data"]
    assert link_data["short_code"] == "launch-2026"
    link_id = link_data["id"]

    # Duplicate alias returns 409 Conflict
    dup = await client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/other", "custom_alias": "launch-2026"},
        headers=csrf_a,
    )
    assert dup.status_code == 409

    # Register second user (clears/overwrites client cookies to user B)
    csrf_b = await _register_and_get_csrf(client, "attacker@example.com")

    # User B cannot view, update, delete, or download owned QR for User A's link
    assert (await client.get(f"/api/v1/links/{link_id}")).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/links/{link_id}",
            json={"original_url": "https://evil.example.com"},
            headers=csrf_b,
        )
    ).status_code == 404
    assert (await client.delete(f"/api/v1/links/{link_id}", headers=csrf_b)).status_code == 404
    assert (await client.get(f"/api/v1/links/{link_id}/qr")).status_code == 404
    assert (await client.get(f"/api/v1/links/{link_id}/analytics")).status_code == 404
